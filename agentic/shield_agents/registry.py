"""The agent catalogue: one source of truth for the code, the Excel sheet, the diagrams and the slides.

Every agent here has a node in graph.py (or learning.py) and the tools listed. Change an agent here and the generated
documents follow (agentic/docs/build/).
"""
from __future__ import annotations

PRINCIPLE = "Models measure. Rules decide. Agents coordinate and explain. People approve."

# Real-time agents, in the order they act on a call.
AGENTS = [
    {
        "key": "gatekeeper", "name": "Gatekeeper", "group": "Before answer",
        "kind": "Deterministic agent (rules + reputation lookups)",
        "when": "While the call is in the IVR, before anyone answers",
        "goal": "Set the starting risk and route the call before anyone says hello.",
        "responsibilities": [
            "Score the calling line: STIR/SHAKEN attestation, VoIP, number not on file, calls and accounts per number, "
            "machine-entered IVR keypresses",
            "Load the account context: risk flags, recent security events, serial-credit pattern",
            "Flag high-risk requests (SIM change, port-out, add a line): they need a liveness check before PROCEED",
            "Recommend the queue: fraud-trained agents when the starting risk is high",
        ],
        "tools": ["check_caller_line", "check_account_risk"],
        "outputs": "Telecom and account signals, high-risk-request flag, pre-answer risk, routing recommendation",
        "alone": "Compute the pre-answer risk; recommend a queue",
        "human": "None per call (the routing rule itself is approved by Care operations)",
        "llm": "None",
        "why_agent": "It acts before any person is on the line and decides where the call goes. It owns the IVR-stage "
                     "evidence and keeps learning from the reputation feed (bad numbers confirmed by the learning loop).",
        "fallback": "No starting risk; the voice and conversation agents still decide once the caller speaks",
        "latency": "< 200 ms (cached reputation lookups)",
        "code": "vshield/signals/context.py",
        "kpi": "Share of fraud calls flagged before answer; routing precision",
        "risk": "Spoofed caller ID: mitigated by attestation checks and by never trusting the number alone",
    },
    {
        "key": "voice_forensics", "name": "Voice Forensics", "group": "Every caller turn",
        "kind": "ML tool agent (two open models, no LLM)",
        "when": "Every caller turn, once there are about 2 seconds of speech",
        "goal": "Answer two questions about the voice: is it synthetic, and is it the account holder?",
        "responsibilities": [
            "Spectra-AASIST: probability the speech is synthetic (deepfake detector)",
            "NVIDIA TitaNet-Large: voiceprint similarity to the consented voiceprint on file",
            "Audio-quality gate: too little or too poor audio lowers the weight, never produces a verdict",
            "Re-score as more caller audio arrives; in production, run challenger models in shadow",
        ],
        "tools": ["score_voice"],
        "outputs": "Synthetic-voice and voiceprint signals with plain-English reasons",
        "alone": "Score the audio; decide the evidence is not yet sufficient",
        "human": "None",
        "llm": "None, on purpose: a measured model judges the audio, not a language model",
        "why_agent": "Two models answer two different questions, and each is fooled by a different attacker: a clone "
                     "matches the voiceprint, a human impersonator passes the deepfake detector. The agent decides how "
                     "much to trust each score as speech accumulates.",
        "fallback": "Weight 0: the call falls back to the checks and to standard verification",
        "latency": "Target <= 150 ms per 4 s window on one GPU (to be load-tested)",
        "code": "vshield/detectors.py, vshield/signals/synthetic_voice.py, vshield/signals/voiceprint.py",
        "kpi": "Fakes caught at a fixed false-alarm budget; voiceprint equal error rate",
        "risk": "New voice generators: covered by the Red Team and champion/challenger in the learning loop",
    },
    {
        "key": "conversation_analyst", "name": "Conversation Analyst", "group": "Every caller turn",
        "kind": "Rules agent; LLM-assisted (advisory) when an approved LLM is configured",
        "when": "Every turn of the transcript",
        "goal": "Read how the caller talks: timing, script, pressure, and whether they say they are an AI.",
        "responsibilities": [
            "Response-latency regularity, disfluencies and barge-in reaction (bots answer with machine-regular timing)",
            "Negotiation-bot playbook and social-engineering pressure (urgency, codes to a new number)",
            "AI self-disclosure: hands the call to the Concierge instead of the fraud path",
            "With an LLM: extract cues with exact quotes (advisory only; a cue must quote the transcript or it is dropped)",
        ],
        "tools": ["analyze_conversation"],
        "outputs": "Behaviour signal, AI-disclosure flag, advisory LLM cues",
        "alone": "Score the conversation",
        "human": "None",
        "llm": "Optional: cue extraction. Advisory, never scored until the learning loop proves it",
        "why_agent": "An AI negotiator can sound human and a cloned voice can read a script; how the caller converses "
                     "is independent evidence. It also recognises the legitimate case: a disclosed AI assistant.",
        "fallback": "Rules only (the LLM is never required)",
        "latency": "Rules < 10 ms; LLM cues asynchronous, never block a decision",
        "code": "vshield/signals/behavior.py",
        "kpi": "Bot recall at a fixed false-alarm budget; cue precision from agent feedback",
        "risk": "LLM invents a cue: it must quote the transcript verbatim or it is discarded",
    },
    {
        "key": "verifier", "name": "Verifier", "group": "Every caller turn",
        "kind": "Deterministic agent",
        "when": "Whenever a check has been asked and answered",
        "goal": "Settle the doubt with the cheapest check that works for this kind of caller.",
        "responsibilities": [
            "Liveness phrase: response delay against the caller's own baseline, and the words repeated",
            "Account-history question: answer matched against records that are not printed on the bill",
            "Owner confirmation: the account holder approves or taps 'Not me' on the phone on file",
            "Marks liveness passed, which a high-risk request needs before PROCEED",
        ],
        "tools": ["evaluate_checks"],
        "outputs": "Liveness and identity signals, liveness-passed flag",
        "alone": "Score the checks",
        "human": "The care agent asks the check (Shield suggests it)",
        "llm": "None today; an approved LLM could judge free-text answers (roadmap)",
        "why_agent": "Different attackers fail different checks: a clone pipeline stalls on a random phrase, a human "
                     "impersonator repeats it easily but cannot answer the account history or approve on the owner's "
                     "phone. It is also what clears genuine customers who made a high-risk request.",
        "fallback": "Standard knowledge-based verification",
        "latency": "< 10 ms",
        "code": "vshield/challenge.py, vshield/identity.py",
        "kpi": "Checks per call; pass rate of genuine customers; fail rate of confirmed fraud",
        "risk": "Breached data answers knowledge questions: questions use non-billing records and rotate",
    },
    {
        "key": "concierge", "name": "Concierge", "group": "Every caller turn",
        "kind": "Deterministic agent (consent flow)",
        "when": "When a caller discloses an AI assistant",
        "goal": "Give legitimate AI assistants a supervised front door instead of treating them as fraud.",
        "responsibilities": [
            "Send a consent request to the account holder's phone on file",
            "Record the consent and set the scope: account information only; credits, SIM and account changes still "
            "need the customer",
            "Future: verified agent identity (signed credentials) and an API front door so assistants need not phone",
        ],
        "tools": ["send_consent_request"],
        "outputs": "Consent state and scope",
        "alone": "Send the consent request (Act-within-guardrails level)",
        "human": "The customer approves on their phone",
        "llm": "None",
        "why_agent": "Customers' AI assistants already phone to negotiate bills. Without a sanctioned path they are "
                     "either blocked (friction for real customers) or served unsupervised (risk).",
        "fallback": "Treated as a disclosed AI assistant: no account changes",
        "latency": "Seconds (the customer's tap)",
        "code": "AUTHORIZED_AGENT path in vshield/fusion.py; consent events in the call data",
        "kpi": "Consented assistant calls served; zero unconsented account changes",
        "risk": "A bot that does not disclose: still faces the voice, conversation and liveness agents",
    },
    {
        "key": "risk_arbiter", "name": "Risk Arbiter", "group": "Every caller turn",
        "kind": "Rules engine, deliberately NOT an LLM",
        "when": "After every turn",
        "goal": "One risk %, verdict and action, identical every time for the same evidence.",
        "responsibilities": [
            "Weighted log-odds fusion of all signals into a 1-99 % risk",
            "Pattern floors: voice clone, bot, someone else's voice, failed check, owner said 'Not me'",
            "Policy: high-risk request needs liveness; AI disclosure goes to the Concierge; bands PROCEED < 40, "
            "STEP_UP 40-80, ESCALATE >= 80",
            "Top reasons in plain English; veto over every other agent",
        ],
        "tools": ["fuse_risk"],
        "outputs": "Risk, verdict, action, allowed actions, top reasons",
        "alone": "Set the risk and what actions are allowed",
        "human": "None per call; rule changes go through the learning loop and sign-off",
        "llm": "None, on purpose: auditable, reproducible, testable",
        "why_agent": "Not an agent by choice. A decision that can hold a customer's account must be explainable and "
                     "repeatable for audit and model-risk review; the agents around it bring the evidence.",
        "fallback": "Standard verification (Shield never blocks a call on its own failure)",
        "latency": "< 5 ms",
        "code": "vshield/fusion.py",
        "kpi": "Decision consistency (same input, same output); false-alarm rate in budget",
        "risk": "Rules drift from reality: the Calibrator re-tunes them weekly with evidence",
    },
    {
        "key": "supervisor", "name": "Call Guardian (Supervisor)", "group": "Every caller turn",
        "kind": "Orchestrator; LLM-assisted when an approved LLM is configured",
        "when": "After every decision",
        "goal": "Choose the next best action within what the Arbiter allows, and tell the agent in one line.",
        "responsibilities": [
            "Run the specialists each turn and keep the shared call state",
            "Choose the next check: identity question for someone else's voice, liveness phrase for a synthetic voice "
            "or a high-risk request, owner confirmation when questions run out",
            "Recommend holds and fraud transfers; ask a person to approve anything that affects the customer",
            "With an LLM: pick among the allowed actions and phrase the hint; anything outside the list is replaced by "
            "the policy default",
        ],
        "tools": ["plan_next_check", "send_owner_confirmation"],
        "outputs": "Next best action and a one-line hint for the care agent",
        "alone": "Suggest; keep listening",
        "human": "Approves holds, owner pushes and fraud transfers",
        "llm": "Optional: choose among allowed actions, phrase the hint",
        "why_agent": "Picking the right check for the caller in front of you is a judgement call that changes turn by "
                     "turn. Asking every caller every check would add the friction Shield exists to remove.",
        "fallback": "Policy default (the rule-based suggestion)",
        "latency": "Policy < 5 ms; LLM hint asynchronous, policy text shown first",
        "code": "Suggestion logic in vshield/session.py",
        "kpi": "Checks per resolved call; agent acceptance of hints",
        "risk": "LLM proposes an unsafe action: only actions on the Arbiter's allowed list can be shown",
    },
    {
        "key": "scribe", "name": "Scribe", "group": "On transfer / end of call",
        "kind": "Generator; LLM-assisted with template fallback",
        "when": "On transfer and at the end of the call",
        "goal": "Let the next agent trust the verification already done, or know exactly why not.",
        "responsibilities": [
            "Handoff card: risk, verdict, evidence, checks done, recommended action",
            "Trust token attached to the transfer (CTI attached data): a verified caller is not re-verified",
            "Fraud referral for escalated calls, with the evidence",
            "With an LLM: a three-sentence summary, checked against the card (risk % and action must match)",
        ],
        "tools": ["write_handoff_card", "file_fraud_referral"],
        "outputs": "Handoff card, trust token, fraud referral",
        "alone": "Write the documents",
        "human": "The receiving agent reads them; fraud analysts own the referral",
        "llm": "Optional: narrative summary, validated against the card",
        "why_agent": "This is the 60-90 seconds saved on every transferred call (about $2.28M a year in the brief) and "
                     "the evidence trail for fraud cases.",
        "fallback": "Template card (always produced)",
        "latency": "Template < 50 ms; LLM summary asynchronous",
        "code": "vshield/handoff.py",
        "kpi": "Transfers without re-verification; handling time after transfer",
        "risk": "Summary contradicts the decision: it is rejected and the template is used",
    },
]

# The learning loop: offline agents that run after calls (learning.py).
LEARNING_AGENTS = [
    {
        "key": "outcome_collector", "name": "Outcome Collector", "group": "Learning loop",
        "kind": "Offline agent (daily)", "when": "Daily, as outcomes arrive",
        "goal": "Label every decision with what really happened.",
        "responsibilities": [
            "Join decisions with outcomes: fraud confirmed, credit reversed, owner said 'Not me', SIM-swap complaint "
            "within 30 days, agent feedback, human overrides",
        ],
        "tools": ["collect_outcomes"], "outputs": "Labelled decisions",
        "alone": "Collect and label", "human": "Fraud analysts confirm cases", "llm": "None",
        "why_agent": "Without labels nothing can be measured or improved; labels arrive days later from several systems.",
        "fallback": "Manual fraud-case review", "latency": "Batch", "code": "agentic/shield_agents/learning.py",
        "kpi": "Share of decisions with a label within 30 days", "risk": "Label delay: report on matured windows only",
    },
    {
        "key": "calibrator", "name": "Calibrator", "group": "Learning loop",
        "kind": "Offline agent (weekly)", "when": "Weekly",
        "goal": "Keep false alarms on real customers inside the agreed budget.",
        "responsibilities": [
            "Re-tune thresholds and fusion weights on a calibration set, report on a held-out set",
            "Propose a change; never apply it (sign-off required)",
        ],
        "tools": ["measure_detectors"], "outputs": "Calibration report and proposed thresholds",
        "alone": "Measure and propose", "human": "Model-risk owner approves changes", "llm": "Optional: report text",
        "why_agent": "Callers, phones and codecs drift; a threshold set once goes stale.",
        "fallback": "Thresholds stay as they are", "latency": "Batch", "code": "scripts/evaluate.py, learning.py",
        "kpi": "False-alarm rate vs budget; catch rate at that budget", "risk": "Overfitting: held-out reporting only",
    },
    {
        "key": "red_team", "name": "Red Team", "group": "Learning loop",
        "kind": "Offline agent (weekly, and on each new voice-generator release)", "when": "Weekly",
        "goal": "Find the fakes Shield misses before fraudsters do.",
        "responsibilities": [
            "Generate fakes with new open-source cloners and TTS from synthetic or consented voices only",
            "Score them; add the misses to a hard-case set",
        ],
        "tools": ["run_red_team"], "outputs": "Catch rate per generator; hard-case set",
        "alone": "Generate and score test fakes", "human": "Consent for any real voice", "llm": "None",
        "why_agent": "Voice generators improve monthly; a detector tested once is a detector that falls behind.",
        "fallback": "Quarterly manual testing", "latency": "Batch", "code": "scripts/build_eval_set.py, learning.py",
        "kpi": "Catch rate on the newest generators", "risk": "Misuse of cloning: consented or synthetic voices only",
    },
    {
        "key": "model_steward", "name": "Model Steward", "group": "Learning loop",
        "kind": "Offline agent (champion/challenger)", "when": "When a challenger model is ready",
        "goal": "Promote a better model only with evidence and a sign-off.",
        "responsibilities": [
            "Run challengers in shadow next to the live model",
            "Promote only if: more fakes caught at the same false-alarm rate on held-out data, the 7 use cases still "
            "pass, and the model-risk owner signs off",
        ],
        "tools": ["compare_champion_challenger"], "outputs": "Promotion decision and weekly report",
        "alone": "Recommend", "human": "Model-risk owner signs off", "llm": "Optional: weekly report text",
        "why_agent": "It is how new detectors (Jegan's ensemble first) reach production safely.",
        "fallback": "Champion stays", "latency": "Batch", "code": "learning.py",
        "kpi": "Time from a new generator to a promoted fix", "risk": "Promoting on in-sample results: held-out only",
    },
]

# Which agent owns which engine signal (switching an agent off removes its signals: ablation.py).
SIGNAL_OWNER = {"telecom": "gatekeeper", "account": "gatekeeper", "synthetic_voice": "voice_forensics",
                "voiceprint": "voice_forensics", "behavior": "conversation_analyst", "challenge": "verifier",
                "identity": "verifier"}

# What the Supervisor may recommend, and who must approve it (the autonomy ladder).
NEXT_ACTIONS = {
    "keep_listening": ("Keep listening; no extra check yet", "Automatic"),
    "ask_liveness_phrase": ("Ask the caller to repeat a random phrase", "Agent asks"),
    "ask_identity_question": ("Ask one account-history question", "Agent asks"),
    "send_owner_confirmation": ("Send 'Is this you calling?' to the phone on file", "Agent approves"),
    "send_consent_request": ("Ask the customer to approve their AI assistant", "Automatic within guardrails"),
    "hold_high_risk_change": ("Hold credits, SIM, port-out and account changes", "Agent approves"),
    "warm_transfer_to_fraud": ("Warm-transfer to Fraud with the handoff card", "Agent approves"),
    "proceed_verified": ("Proceed; no re-verification on transfer", "Automatic"),
}
NEVER = ["Hang up on a caller", "Refuse service", "Change an account", "Apply or remove a credit"]

AUTONOMY = [
    ("0", "Shadow", "Scores silently; compared with outcomes", "Pilot start"),
    ("1", "Advise", "Hint and suggested check on the agent's screen", "Today's prototype"),
    ("2", "Act with approval", "Owner push, hold a high-risk change, fraud referral: the agent clicks to confirm",
     "After shadow proves the false-alarm rate"),
    ("3", "Act within guardrails", "Consent push and trust token sent automatically", "After level 2 proves itself"),
    ("-", "Never", "; ".join(NEVER), "Never, at any level"),
]


def all_agents() -> list[dict]:
    return AGENTS + LEARNING_AGENTS


def by_key(key: str) -> dict:
    return next(a for a in all_agents() if a["key"] == key)
