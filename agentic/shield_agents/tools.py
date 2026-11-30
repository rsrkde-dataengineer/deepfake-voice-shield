"""LangChain tools: the agents' hands. Each wraps the verified Shield engine (../vshield) without changing it.

Tools take and return plain JSON, so every call shows up in LangSmith with its exact inputs and outputs: a reviewer can
see what each agent saw and what it concluded. Tools marked "simulated" stand in for systems that are not connected in
the prototype (customer app push).
"""
from __future__ import annotations

import json
from dataclasses import asdict

import numpy as np
from langchain_core.tools import tool

from vshield import challenge, fusion, handoff, identity
from vshield.models import RiskSnapshot, SignalResult, Turn
from vshield.signals import behavior, context, synthetic_voice, voiceprint

from .registry import NEXT_ACTIONS


def plain(obj):
    """JSON-safe copy (numpy numbers and tuples become plain Python), so state and traces serialise cleanly."""
    def conv(o):
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o).__name__)
    return json.loads(json.dumps(obj, default=conv))


def sig(s: SignalResult | None) -> dict | None:
    return plain(asdict(s)) if s is not None else None


def as_signal(d: dict) -> SignalResult:
    return SignalResult(**d)


def turns_of(turns: list[dict]) -> list[Turn]:
    return [Turn.from_dict(t) for t in turns]


# ---- Gatekeeper ------------------------------------------------------------------------------------------------
@tool
def check_caller_line(telecom: dict, account: dict) -> dict:
    """Score the calling line before the call is answered: STIR/SHAKEN attestation, VoIP, number not on file, calls
    and accounts per number, machine-entered IVR keypresses. Returns a signal (score 0 genuine .. 1 fraud)."""
    return sig(context.telecom(telecom, account))


@tool
def check_account_risk(account: dict, telecom: dict) -> dict:
    """Account and security context: risk flags, recent security events, high-risk request, serial-credit pattern."""
    return sig(context.account_context(account, telecom))


# ---- Voice Forensics -------------------------------------------------------------------------------------------
@tool
def score_voice(caller_turn: dict | None, account: dict, live_scores: dict | None = None) -> dict:
    """Run the two voice models on the caller's audio so far: Spectra-AASIST probability of synthetic speech and NVIDIA
    TitaNet-Large similarity to the consented voiceprint on file. Uses the scores stored with the call (computed on
    the real audio by scripts/score_calls.py) unless live_scores are given."""
    span = (caller_turn or {}).get("audio_span")
    secs = float(span[1]) if span else 0.0
    scores = live_scores or (caller_turn or {}).get("scores") or {}
    p, sim = (scores.get("synthetic_voice"), scores.get("voice_similarity")) if span else (None, None)
    return {"p_synthetic": p, "similarity": sim, "seconds": secs,
            "synthetic_voice": sig(synthetic_voice.analyze(p, secs)),
            "voiceprint": sig(voiceprint.analyze(sim, secs, account))}


# ---- Conversation Analyst --------------------------------------------------------------------------------------
@tool
def analyze_conversation(turns: list[dict]) -> dict:
    """Behaviour from the transcript and its timing: response-latency regularity, disfluencies, barge-in reaction,
    negotiation-bot playbook, social-engineering pressure, AI self-disclosure."""
    return sig(behavior.analyze(turns_of(turns)))


# ---- Verifier --------------------------------------------------------------------------------------------------
@tool
def evaluate_checks(turns: list[dict], account: dict) -> dict:
    """Score the checks done so far: the liveness phrase (response delay against the caller's own baseline, words
    repeated) and identity (account-history answers, the owner's tap on the phone on file)."""
    t = turns_of(turns)
    live = challenge.evaluate(t, behavior.caller_latencies(t))
    ids = identity.evaluate(t, account)
    return plain({"liveness": live, "identity": ids, "liveness_passed": any(r["passed"] for r in live),
                  "challenge": sig(challenge.as_signal(live)), "identity_signal": sig(identity.as_signal(ids))})


@tool
def send_owner_confirmation(account_id: str, reason: str) -> dict:
    """Send 'Is this you calling?' to the account holder's phone on file. Simulated in the prototype: the customer's
    answer arrives as an event in the call."""
    return {"sent": True, "account_id": account_id, "channel": "customer app push to the device on file (simulated)",
            "reason": reason}


# ---- Concierge -------------------------------------------------------------------------------------------------
@tool
def send_consent_request(account_id: str, assistant_said: str) -> dict:
    """Ask the account holder to approve the AI assistant calling for them. Simulated in the prototype."""
    return {"sent": True, "account_id": account_id, "channel": "customer app push to the device on file (simulated)",
            "scope_if_approved": "Account information only; credits, SIM and account changes still need the customer",
            "assistant_said": assistant_said}


# ---- Risk Arbiter ----------------------------------------------------------------------------------------------
def allowed_actions(decision: dict, pending_check: bool, consent_approved: bool) -> list[str]:
    """What the Supervisor may recommend for this decision (its guardrail)."""
    a = decision["action"]
    if a == "PROCEED":
        return ["proceed_verified"] if decision["verdict"] == "Likely genuine customer" else ["keep_listening"]
    if a == "AUTHORIZED_AGENT":
        return ["keep_listening"] if consent_approved else ["send_consent_request", "keep_listening"]
    out = ["keep_listening"] if pending_check else []
    if a == "ESCALATE":
        out += ["warm_transfer_to_fraud"]
    out += ["ask_identity_question"] if decision.get("pattern") == "other_voice" else ["ask_liveness_phrase"]
    return out + ["send_owner_confirmation", "hold_high_risk_change"]


@tool
def fuse_risk(signals: dict, high_risk_request: bool = False, liveness_passed: bool = False,
              consent_approved: bool = False) -> dict:
    """The Risk Arbiter's rulebook (vshield/fusion.py): weighted log-odds fusion of all signals, pattern floors (clone,
    bot, someone else's voice, failed check, owner said 'Not me') and policy. Deterministic and auditable: no LLM."""
    d = fusion.fuse({k: as_signal(v) for k, v in signals.items()}, high_risk_request=high_risk_request,
                    liveness_passed=liveness_passed, consent_approved=consent_approved)
    return plain(asdict(d))


# ---- Supervisor ------------------------------------------------------------------------------------------------
@tool
def plan_next_check(call: dict, account: dict, decision: dict, turns: list[dict], liveness: list[dict],
                    identity_results: list[dict]) -> dict | None:
    """The policy's next check: an account-history question when the voice is someone else's, a liveness phrase
    otherwise; nothing while a check is still waiting for its answer or when the risk is low."""
    last = turns[-1] if turns else None
    pending = last is not None and bool(last.get("challenge") or last.get("question"))
    if decision["action"] not in ("STEP_UP", "ESCALATE") or pending:
        return None
    if decision.get("pattern") == "other_voice":
        if identity_results:
            return None
        return identity.suggest(account, {t["question"]["record"] for t in turns if t.get("question")})
    if liveness:
        return None
    return challenge.suggest(call, sum(1 for t in turns if t.get("challenge")))


def policy_action(decision: dict, check: dict | None, pending: bool, consent_approved: bool) -> str:
    """The rule-based next best action (the Supervisor's fallback when there is no LLM or its answer is rejected)."""
    if check:
        return {"phrase_repeat": "ask_liveness_phrase", "record_question": "ask_identity_question",
                "phone_confirmation": "send_owner_confirmation"}.get(check["type"], "keep_listening")
    a = decision["action"]
    if a == "PROCEED":
        return "proceed_verified" if decision["verdict"] == "Likely genuine customer" else "keep_listening"
    if a == "AUTHORIZED_AGENT":
        return "keep_listening" if consent_approved else "send_consent_request"
    if pending:
        return "keep_listening"
    return "warm_transfer_to_fraud" if a == "ESCALATE" else "hold_high_risk_change"


def action_label(key: str) -> str:
    return NEXT_ACTIONS[key][0]


# ---- Scribe ----------------------------------------------------------------------------------------------------
def snapshot_of(snap: dict) -> RiskSnapshot:
    return RiskSnapshot(turn_idx=snap["turn_idx"], risk=snap["risk"], verdict=snap["verdict"], action=snap["action"],
                        action_text=snap["action_text"],
                        signals={k: as_signal(v) for k, v in snap["signals"].items()},
                        top_reasons=snap["reasons"], suggested_challenge=snap.get("check"),
                        challenge_results=snap.get("liveness", []), identity_results=snap.get("identity", []))


@tool
def write_handoff_card(call: dict, account: dict, final: dict, history: list[dict]) -> str:
    """The transfer handoff card (vshield/handoff.py): risk, verdict, evidence, checks done and what the receiving
    agent should do. A verified caller is marked 'no re-verification needed'."""
    return handoff.handoff_card(call, account, snapshot_of(final), [snapshot_of(h) for h in history])


@tool
def file_fraud_referral(call: dict, account: dict, final: dict) -> str:
    """The fraud referral for an escalated call: classification, signals with evidence, the caller's own words."""
    return handoff.fraud_referral(call, account, snapshot_of(final))


def is_verified(final: dict) -> bool:
    return final["action"] == "PROCEED" and final["verdict"] == "Likely genuine customer"


ALL_TOOLS = [check_caller_line, check_account_risk, score_voice, analyze_conversation, evaluate_checks,
             send_owner_confirmation, send_consent_request, fuse_risk, plan_next_check, write_handoff_card,
             file_fraud_referral]
