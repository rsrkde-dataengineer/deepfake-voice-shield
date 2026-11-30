# Design: Deepfake Voice Shield, phase 1

> **Models measure. Rules decide. The LLM explains. People approve.**

Diagrams: `docs/Shield_phase1_architecture.drawio` (1 flow, 2 LangGraph, 3 GCP GKE), PNGs in `docs/img/`.
Agents and decision table as a workbook: `docs/Shield_phase1.xlsx`. Two slides: `docs/Shield_phase1_slides.pptx`.

## 1. Scope

Phase 1 screens callers **at the IVR**, before an agent answers, with three agents and a rules orchestrator. The pilot
screens option 7 (save desk), where AI bargaining bots ask for credits and retention offers. In-call checks and the
learning loop are phases 2 and 3 (already built as the 8-agent version, tag `agentic-8-agent-snapshot`).

## 2. Flow

```
Caller presses 7 → IVR asks "Please repeat: <phrase>" + reason for calling → ~15 s voice sample
  → IVR API (POST /ivr/screen)
  → Orchestrator (rules)
      → Synthetic Voice Agent (Spectra-AASIST): spoof probability p          always first
      → Similarity Agent (NVIDIA TitaNet): cosine s vs the enrolled voice   only if p < 70 %
  → Recommendation Agent: decision table → action; optional LLM writes the story (checked); card + trust token
  → Care agent (the trust token travels with any transfer)
```

## 3. The agents

| Agent | Kind | Job | Why it is needed |
|---|---|---|---|
| IVR API layer | Rules / API | Option, screened?, 15 s sample, caller ID, account | One integration point for the IVR vendor; fail-safe |
| Orchestrator | Rules, not an LLM | Picks the next agent from the state | Predictable, auditable, cheap; phase 2 adds agents by adding routes |
| Synthetic Voice Agent | ML: Spectra-AASIST | Is it a real human voice? | Catches bots and clones, including clones that fool the voiceprint |
| Similarity Agent | ML: TitaNet-Large | Is it the account holder? | Catches human impostors and negotiators, whom the deepfake detector rightly calls human |
| Recommendation Agent | Rules + optional LLM | Action, story, card, trust token | One instruction a care agent can follow; removes re-verification on transfer |

## 4. Decision table (`shield/policy.py`)

| When | Action | Next step |
|---|---|---|
| p ≥ 70 % | ESCALATE | AI voice: no credits or changes; fraud desk; never hang up |
| p ≥ 70 % and the caller says it is an AI assistant | CONSENT | Consent push to the owner before acting |
| 50 % ≤ p < 70 % | VERIFY | Push confirmation, even if the voiceprint matches |
| p < 50 %, s ≥ 0.70 | PROCEED | Verified: no re-verification, also after a transfer |
| p < 50 %, 0.55 < s < 0.70 | VERIFY | Push or an account-history question |
| p < 50 %, s ≤ 0.55 | VERIFY | Not the holder: no account details; push to the owner; fraud desk if the owner says no |
| p < 50 %, no voiceprint | VERIFY | Normal verification + push; offer enrollment with consent |
| option not screened | STANDARD | Normal verification |

**Thresholds.** Spectra-AASIST 0.5 is the model card's threshold (0 of 120 real phone voices reached it on our
held-out set); 0.70 marks "clearly AI". TitaNet: same speaker ≥ 0.70 (dev-clean minimum 0.72 on the phone line),
different speaker ≤ 0.55 (0 of 2,280 same-gender impostor pairs reached 0.70).

**Why synthetic first.** A clone matches the voiceprint (our clone: 0.79; 97 % of clones in our test did). A caller is
verified only when the voice is not synthetic **and** matches. **Why similarity for every non-AI voice.** Impostors
and bill negotiators are real people (spoof 1-3 %); only the voiceprint catches them (0.01 or lower).

**Similarity for clear AI voices** is skipped by default (your design: it cannot change the decision). With
`SHIELD_ALWAYS_SIMILARITY=1` it runs anyway, and the card says "a targeted clone of this customer" when the AI voice
matches the voiceprint: useful to the fraud team (the customer's voice has leaked).

## 5. Guardrails

| Rule | How |
|---|---|
| The LLM never decides | Action and next step come from `policy.decide()`; the LLM only writes the story |
| Story check | Must contain the action word; no "verified" unless PROCEED; no "hang up"; ≤ 700 characters. Otherwise the template |
| LLM down or not approved | Template story; nothing else changes |
| Never hang up | Every action keeps the caller with a person |
| Fail-safe | Shield is not in the audio path. Down or slower than 2 s → the call runs as today |
| AASIST3 ensemble | Shadow only: its result is in-sample and it missed 3 fakes the current model catches; needs Tech Coach approval |

## 6. LangGraph (`shield/graph.py`)

`START → ivr_intake → orchestrator ⇄ {synthetic, similarity} → recommendation → END`. The orchestrator writes
`state.next`; a conditional edge routes on it. Each node is a LangSmith span, and `trace` collects one plain-English
line per step for the terminal, the UI and the handoff. State fields: `shield/state.py`.

## 7. Production on GCP (diagram page 3)

- **Entry:** the IVR platform calls `POST /ivr/screen` over Cloud Interconnect through an internal load balancer.
- **GKE (regional, private, Workload Identity, Binary Authorization):** `shield-api` (FastAPI + LangGraph, CPU pool,
  HPA) and `shield-models` (NVIDIA Triton serving Spectra-AASIST and TitaNet on one L4 GPU pool, under 1 s per sample).
  Optional LLM via Vertex AI (Private Service Connect) or NVIDIA NIM.
- **Data, inside VPC Service Controls:** AlloyDB (voiceprints, CMEK), Memorystore (trust tokens, 60 min), Pub/Sub
  (decision events), BigQuery + Looker (outcomes, against the chip_cs Handoffs baseline), Cloud Storage (weights).
- **Security and operations:** Cloud KMS, Secret Manager, Cloud DLP before any LLM, Cloud Monitoring and Logging,
  LangSmith with redaction. Release: Cloud Build (runs the tests) → Artifact Registry (signed) → Cloud Deploy
  (shadow → 5 % → 100 %).

## 8. What phase 1 does not cover

An attacker who passes the IVR sample and only then hands over to a bot, mid-call voice changes, and
caller-ID or account risk signals. Phase 2 adds them (Conversation Analyst, Verifier, Gatekeeper).
