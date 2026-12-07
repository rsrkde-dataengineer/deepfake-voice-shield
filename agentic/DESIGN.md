# Design: Deepfake Voice Shield, phase 1

> **Models measure. Rules decide. The LLM explains. People approve.**

Diagrams: `docs/Shield_phase1_architecture.drawio` (1 flow, 2 LangGraph, 3 GCP GKE, 4 models: ensemble, tuning,
learning loops), PNGs in `docs/img/`. Agents, decision table and the three paths as a workbook:
`docs/Shield_phase1.xlsx`. Three slides (design, evidence, models): `docs/Shield_phase1_slides.pptx`.

## 1. Scope

Phase 1 screens callers with three agents and a rules orchestrator, **wherever Shield can hear the caller**: in the
IVR when the IVR is voice-based, otherwise in the first 15 seconds with the care agent. The pilot screens option 7
(save desk), where AI bargaining bots ask for credits and retention offers. In-call checks beyond the first 15 seconds
and the learning loop are phases 2 and 3 (already built as the 8-agent version, tag `agentic-8-agent-snapshot`).

## 2. Where Shield listens: three paths

| Path | When | What Shield scores | An AI voice is... |
|---|---|---|---|
| **A** | Voice IVR, the IVR check is sure | the caller's IVR answer (~15 s) | **contained in the IVR**: no self-service, the IVR routes the call to the fraud desk with the card |
| **B** | Keypad IVR (touch-tone only): the IVR hears no voice | the first 15 s of the caller's speech with the care agent | **contained during the agent call**: the card turns red, the agent transfers to the fraud desk |
| **C** | Voice IVR, the IVR check is **not sure**: less than 4 s of speech, spoof 50-70 %, or a weak voiceprint (0.55-0.70) | everything heard so far: the IVR answer + the first 15 s with the agent | **contained during the agent call** |

In one line: *check in the IVR if it can hear the caller; otherwise in the first 15 seconds with the agent; if the IVR
is not sure, listen longer with the agent.* Nobody is ever hung up on.

```
Caller picks option 7
  ├─ Voice IVR:  "Please repeat: <phrase>" + reason for calling → ~15 s answer
  │     → IVR check (POST /ivr/screen): Orchestrator → Synthetic → [Similarity] → Recommendation
  │          ├─ AI voice → A: contained in the IVR (fraud desk, card)
  │          ├─ sure     → A: to a care agent with the card (+ trust token if verified)
  │          └─ not sure → C: agent check (below), on the IVR answer + the first 15 s with the agent
  └─ Keypad IVR: no voice → B: agent check
        → Agent check (POST /call/screen): the same agents on the first 15 s with the agent
             ├─ AI voice → contained during the agent call (card turns red; fraud desk)
             └─ human    → the card updates: PROCEED / VERIFY / CONSENT
```

Until the agent check has heard the caller, the agent's card says **CHECKING**: help the caller, but hold any credits
or account changes (about 15 seconds).

## 3. The agents (the same in both places)

| Agent | Kind | Job | Why it is needed |
|---|---|---|---|
| IVR API layer | Rules / API | Option, screened?, IVR type, the IVR answer, caller ID, account | One integration point for the IVR vendor; fail-safe |
| Agent call API layer | Rules / API | The first 15 s of the caller's speech with the agent (contact-centre audio fork) | Lets Shield hear keypad callers and settle "not sure" |
| Orchestrator | Rules, not an LLM | Where to listen (IVR, agent call or both) and which agent runs next | Predictable, auditable, cheap; phase 2 adds agents by adding routes |
| Synthetic Voice Agent | ML: Spectra-AASIST | Is it a real human voice? | Catches bots and clones, including clones that fool the voiceprint |
| Similarity Agent | ML: TitaNet-Large | Is it the account holder? | Catches human impostors and negotiators, whom the deepfake detector rightly calls human |
| Recommendation Agent | Rules + optional LLM | Action, where it was decided, route, story, card, trust token | One instruction a care agent can follow; removes re-verification on transfer |

## 4. Decision table (`shield/policy.py`)

Each check (IVR or agent) gets one outcome. **\*** = not sure in the IVR: listen longer with the agent. The last
finished check decides: the agent check only runs when there was no IVR voice or the IVR check was not sure.

| When | Action | Next step |
|---|---|---|
| p ≥ 70 % | ESCALATE | AI voice: no credits or changes; fraud desk; never hang up |
| p ≥ 70 % and the caller says it is an AI assistant | CONSENT | Consent push to the owner before acting |
| 50 % ≤ p < 70 % **\*** | VERIFY | Push confirmation, even if the voiceprint matches |
| p < 50 %, s ≥ 0.70 | PROCEED | Verified: no re-verification, also after a transfer |
| p < 50 %, 0.55 < s < 0.70 **\*** | VERIFY | Push or an account-history question |
| p < 50 %, s ≤ 0.55 | VERIFY | Not the holder: no account details; push to the owner; fraud desk if the owner says no |
| p < 50 %, no voiceprint | VERIFY | Normal verification + push; offer enrollment with consent |
| less than 4 s of speech **\*** | VERIFY | Normal verification + push (only if the agent check also hears too little) |
| the agent check has not heard the caller yet | CHECKING | Help, but hold credits and changes until the card updates |
| option not screened | STANDARD | Normal verification |

**Thresholds.** Spectra-AASIST 0.5 is the model card's threshold (0 of 120 real phone voices reached it on our
held-out set); 0.70 marks "clearly AI". TitaNet: same speaker ≥ 0.70 (dev-clean minimum 0.72 on the phone line),
different speaker ≤ 0.55 (0 of 2,280 same-gender impostor pairs reached 0.70). 4 s is one Spectra-AASIST window:
less than that is too little to judge.

**Why synthetic first.** A clone matches the voiceprint (our clone: 0.79; 97 % of clones in our test did). A caller is
verified only when the voice is not synthetic **and** matches. **Why similarity for every non-AI voice.** Impostors
and bill negotiators are real people (spoof 1-3 %); only the voiceprint catches them (0.01 or lower).

**Similarity for clear AI voices** is skipped by default (it cannot change the decision). With
`SHIELD_ALWAYS_SIMILARITY=1` it runs anyway, and the card says "a targeted clone of this customer" when the AI voice
matches the voiceprint: useful to the fraud team (the customer's voice has leaked).

## 5. Guardrails

| Rule | How |
|---|---|
| The LLM never decides | Action and next step come from `policy.py`; the LLM only writes the story |
| Story check | Must contain the action word; no "verified" unless PROCEED; no "hang up"; ≤ 700 characters. Otherwise the template |
| LLM down or not approved | Template story; nothing else changes |
| Never hang up | Every action keeps the caller with a person; "contained" means routed to the fraud desk |
| Hold while listening | CHECKING card: no credits or changes until the agent check has heard the caller |
| Fail-safe | Shield is not in the audio path. Down or slower than 2 s → the call runs as today |
| AASIST3 ensemble | Shadow only: its result is in-sample and it missed 3 fakes the current model catches; needs Tech Coach approval |

## 6. LangGraph (`shield/graph.py`)

`START → ivr_intake → orchestrator ⇄ {synthetic, similarity, agent_intake} → recommendation → END`. The orchestrator
writes `state.next`; a conditional edge routes on it. `ivr_intake` sets the IVR check (voice IVR) or none (keypad);
`agent_intake` sets the agent check (the first 15 s with the agent, plus the IVR answer). Each finished check is
appended to `state.checks`. `upto="ivr"` stops after the IVR and returns the CHECKING card (what `POST /ivr/screen`
answers when the agent check is still to come). Each node is a LangSmith span; `trace` collects one plain-English line
per step. State fields: `shield/state.py`.

## 7. Production on GCP (diagram page 3)

- **Entry:** the IVR platform calls `POST /ivr/screen`; for keypad calls and "not sure" calls the contact-centre
  platform forks the first 15 s of the caller's audio with the agent and calls `POST /call/screen` with the
  `screen_id`. Both over Cloud Interconnect through an internal load balancer.
- **GKE (regional, private, Workload Identity, Binary Authorization):** `shield-api` (FastAPI + LangGraph, CPU pool,
  HPA) and `shield-models` (NVIDIA Triton serving Spectra-AASIST and TitaNet on one L4 GPU pool, under 1 s per sample).
  Optional LLM via Vertex AI (Private Service Connect) or NVIDIA NIM.
- **Data, inside VPC Service Controls:** AlloyDB (voiceprints, CMEK), Memorystore (pending screenings and trust
  tokens, 60 min), Pub/Sub (decision events), BigQuery + Looker (outcomes, against the chip_cs Handoffs baseline),
  Cloud Storage (weights).
- **Security and operations:** Cloud KMS, Secret Manager, Cloud DLP before any LLM, Cloud Monitoring and Logging,
  LangSmith with redaction. Release: Cloud Build (runs the tests) → Artifact Registry (signed) → Cloud Deploy
  (shadow → 5 % → 100 %).

## 8. What phase 1 does not cover

An attacker who passes a sure IVR check and only then hands over to a bot (Shield does not listen again after a sure
IVR decision), voice changes after the first 15 s with the agent, and caller-ID or account risk signals. Phase 2 adds
them (Conversation Analyst, Verifier, Gatekeeper). The demo calls are clear even at 3 s, so in the demo "not sure"
comes from a short IVR answer; the 50-70 % and weak-voiceprint cases are covered by tests with set scores.
