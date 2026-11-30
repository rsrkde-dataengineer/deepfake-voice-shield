# Deepfake Voice Shield: agentic architecture

**Shield is a team of specialist AI agents that guards every Customer Care call from the IVR to the handoff, acts
across channels with a person's approval, and learns after every call.**

The principle behind every design choice:

> **Models measure. Rules decide. Agents coordinate and explain. People approve.**

- Two measured voice models (NVIDIA TitaNet-Large, Spectra-AASIST) and behaviour rules produce the evidence.
- A deterministic Risk Arbiter (the verified `vshield/fusion.py`) turns the evidence into risk, verdict and allowed
  actions. It is never an LLM: the same evidence always gives the same answer, and every answer has reasons.
- Agents decide what to look at, which check to ask next, what to hand over, and how to improve next week.
- An approved LLM is optional. It phrases, summarises and spots conversational cues, inside validation and with a
  rules fallback. Shield works with no LLM at all.
- People approve anything that affects a customer. Shield never hangs up, refuses service or changes an account.

## 1. Why agents, not one model

1. **Attackers differ, so the evidence must come from specialists.** The voice clone in our tests matched the
   voiceprint (TitaNet 0.82, over the 0.70 match line) while the deepfake detector said 98 % synthetic. A human
   impersonator is the mirror image: 1-6 % synthetic, voiceprint about 0.0. Our "Real or clone?" game showed the same on
   a teammate's voice: a consumer-app clone fooled the detector (11 %), the voiceprint caught it (0.30).
2. **Checks must be chosen, not applied to everyone.** A liveness phrase stops a clone pipeline but not a human
   impersonator; an account-history question stops the impersonator but adds friction for genuine customers. Choosing
   the cheapest check that settles the doubt, turn by turn, is a judgement: the Supervisor's job.
3. **Attackers adapt, so the defence must learn.** Voice generators improve monthly. The learning loop labels outcomes,
   re-tunes thresholds, red-teams new generators and promotes better models only with evidence.

**Evidence that every agent earns its place:** `agentic/reports/ablation.json` switches each agent off in turn and
replays the seven verified calls (a check counts only if Shield asked for it; no answers are invented). Switching off
any one agent produces at least one wrong or degraded outcome: a missed bill negotiator (Voice Forensics), a customer's
AI assistant sent to Fraud (Conversation Analyst), a genuine customer held (Verifier, Supervisor), a SIM change
approved without the required liveness check (Gatekeeper), an assistant that can never get consent (Concierge), and no
handoff on any transfer (Scribe). Details: the Excel sheet, "Ablation".

## 2. The agent team

| # | Agent | Kind | Acts | Job | May do alone | Needs a person |
|---|---|---|---|---|---|---|
| 1 | Gatekeeper | Rules + reputation lookups | IVR, before answer | Starting risk, high-risk-request flag, routing | Score, recommend queue | - |
| 2 | Voice Forensics | ML tool agent (2 models) | Every caller turn | Is the voice synthetic? Is it the holder? | Score | - |
| 3 | Conversation Analyst | Rules; LLM advisory | Every turn | Bot timing, playbook, pressure, AI disclosure | Score | - |
| 4 | Verifier | Deterministic | When a check is answered | Liveness phrase, account question, owner's tap | Score checks | Agent asks the check |
| 5 | Concierge | Deterministic consent flow | AI disclosed | Consent push, scope for AI assistants | Send consent request | Customer approves |
| 6 | Risk Arbiter | Rules engine, NOT an LLM | After every turn | Risk %, verdict, allowed actions; veto | Decide | - |
| 7 | Call Guardian (Supervisor) | Orchestrator; LLM optional | After every decision | Next best action, one-line hint | Suggest | Holds, pushes, fraud transfer |
| 8 | Scribe | Generator; LLM optional | Transfer / end | Handoff card, trust token, fraud referral | Write | - |
| 9 | Outcome Collector | Offline, daily | After calls | Labels from fraud cases, reversals, "Not me" | Label | Analysts confirm |
| 10 | Calibrator | Offline, weekly | After calls | Thresholds within the false-alarm budget | Propose | Model-risk sign-off |
| 11 | Red Team | Offline, weekly | After calls | New generators' fakes, hard cases | Generate (consented voices) | Consent |
| 12 | Model Steward | Offline, champion/challenger | On demand | Promote only with evidence | Recommend | Model-risk sign-off |

Full detail (responsibilities, tools, fallback, latency, KPI, risks): `shield_agents/registry.py` and the Excel sheet.

## 3. How one call flows

```
Pre-answer      IVR ─► Gatekeeper ─► Risk Arbiter ─► Supervisor      (starting risk, route, "listening")
Every turn      Listen (streaming ASR turn) ─┬► Voice Forensics ─┐
                                             ├► Conversation Analyst ─┤
                                             ├► Verifier ─────────┤─► Risk Arbiter ─► Supervisor ─► agent screen
                                             └► Concierge ────────┘        (risk %, verdict, next best action)
End of call     [Human approval if ESCALATE] ─► Scribe (handoff card, trust token, fraud referral)
After the call  Outcome Collector ─► Calibrator ─► Red Team ─► Model Steward ─► [model-risk sign-off]
```

The four specialists run in parallel on each turn (LangGraph fan-out); the Arbiter waits for all four (fan-in).

**Sequence, voice-clone call (from the replay):**
1. IVR: SIM change, VoIP, attestation C. Gatekeeper flags a high-risk request; starting risk is elevated.
2. Caller turn 1: Voice Forensics 97 % synthetic but voiceprint 0.80 (match). Arbiter: clone pattern, STEP_UP.
   Supervisor: "ask the liveness phrase".
3. Agent asks "silver maple eighteen". The clone answers in 2.6 s against a 1.1 s baseline. Verifier: failed.
4. Arbiter: 88 %, ESCALATE. Supervisor recommends a warm transfer to Fraud; the care agent approves.
5. Scribe writes the handoff card and the fraud referral. The receiving agent does not re-ask the same questions.

## 4. Shared call state (LangGraph)

| Field | Written by | Meaning |
|---|---|---|
| `call`, `account` | load | The call (metadata, scripted turns in the prototype) and the fictional account |
| `turns`, `cursor` | Listen | Turns heard so far |
| `pre_call` | Gatekeeper | High-risk request, routing |
| `signals` | specialists (merged) | One `SignalResult` per signal: score 0-1, weight, reasons |
| `checks` | Verifier | Liveness and identity results |
| `consent` | Concierge | AI assistant disclosed, consent, scope |
| `decision` | Risk Arbiter | Risk, verdict, action, allowed actions, reasons |
| `suggestion` | Supervisor | Next best action, hint, source (policy or LLM) |
| `history`, `trace` | all (appended) | Snapshot per turn; what each agent did, in order |
| `handoff`, `review` | Scribe, human | Documents; the person's approval or override |

In production the state is keyed by the call ID and checkpointed (Memorystore for Redis), so a transfer to another
agent continues the same state.

## 5. Guardrails

| Risk | Guardrail |
|---|---|
| LLM decides who is a fraudster | It cannot: the Arbiter alone sets risk and allowed actions |
| LLM proposes an unsafe action | Supervisor output must be on the Arbiter's allowed list, otherwise the policy default is used |
| LLM invents evidence | Conversation cues must quote the transcript verbatim, otherwise dropped; cues are advisory |
| Summary contradicts the decision | Scribe summary must state the same risk % and action, otherwise the template is used |
| LLM unavailable or slow | Every LLM step has a rules fallback; LLM work never blocks the per-turn decision |
| Shield unavailable | Fail-safe: the call proceeds with today's standard verification; Shield never blocks a call |
| Customer harmed by a false alarm | Step up, never refuse; never auto-hang-up; false-alarm budget enforced by the Calibrator |
| Biometric data | Voiceprints only with consent; encrypted (CMEK), retention policy, VPC Service Controls perimeter |
| PII in traces and LLM prompts | Redaction (Cloud DLP) before the LLM and before tracing; self-hosted LangSmith option |

**Autonomy ladder:** 0 Shadow (scores silently) → 1 Advise (today) → 2 Act with approval (owner push, hold a
change, fraud referral: the agent clicks) → 3 Act within guardrails (consent push, trust token). **Never:** hang up,
refuse service, change an account, apply or remove a credit.

## 6. The learning loop

1. **Outcome Collector** joins decisions with outcomes days later: fraud confirmed, credit reversed, owner "Not me",
   SIM-swap complaint within 30 days, agent thumbs up/down, human overrides.
2. **Calibrator** re-tunes thresholds and weights weekly against a fixed false-alarm budget (calibrate on one set,
   report on a held-out set: the method in `scripts/evaluate.py`). It proposes; it never applies.
3. **Red Team** generates fakes with each new open-source generator (synthetic or consented voices only) and adds the
   misses to a hard-case set: the "Real or clone?" game, automated weekly.
4. **Model Steward** runs challengers in shadow. Promotion rule: more fakes caught at the same false-alarm rate on
   held-out data, the seven use cases still pass, and the model-risk owner signs off. First challenger: Jegan's
   Spectra-AASIST + AASIST3 ensemble (18/32 modern fakes vs 1/32 today at zero false alarms, small in-sample set).
5. **Fraud intelligence** flows back: confirmed bad numbers to the Gatekeeper's reputation list.

## 7. Production on Google Cloud (GKE)

### Components

| Layer | Component | GCP service | Why |
|---|---|---|---|
| Telephony | Audio fork from the session border controller (SIPREC) or the contact-centre platform's audio-stream API | Cloud Interconnect to GCP | Audio never crosses the public internet |
| Media | Media gateway + voice-activity detection, splits caller/agent audio | GKE (CPU pool) | Long-lived streams, low latency |
| Speech | Streaming ASR, NVIDIA Parakeet on Riva | GKE (L4 GPU pool) | Open model, on our cluster, word timestamps for the Conversation Analyst |
| Models | NVIDIA Triton serving TitaNet-Large and Spectra-AASIST (plus challengers in shadow) | GKE (L4 GPU pool) | Batching across calls, GPU sharing |
| Agents | LangGraph call-guardian service (Gatekeeper ... Scribe) | GKE (CPU pool), HPA/KEDA on Pub/Sub backlog | Stateless pods, state in Redis |
| Events | Turn, decision and outcome events | Pub/Sub | Decouples media, agents, analytics |
| Hot state | Call state and LangGraph checkpoints (24 h TTL) | Memorystore for Redis | Millisecond reads; survives a pod restart and a transfer |
| Records | Decisions, audit log, consent records, voiceprint metadata | AlloyDB for PostgreSQL (CMEK) | Transactional, auditable |
| Biometrics | Voiceprint embeddings (192 numbers per customer, consented) | AlloyDB (CMEK, Cloud HSM key), VPC Service Controls | Biometric data treated as most sensitive |
| LLM (optional) | NVIDIA NIM (e.g. Nemotron) on GKE, or Vertex AI via Private Service Connect | GKE GPU pool or Vertex AI | Data stays in the perimeter; approval by the Tech Coach |
| Agent desktop | Gateway pushing the risk, hint and handoff card to the agent's screen; CTI attached data for the trust token | GKE (CPU), internal load balancer, WebSocket/gRPC | Sub-second updates |
| Integrations | IVR intent and keypress timing, CTI events, caller-ID reputation, account risk store, billing, fraud case system, customer app push | Private connectivity, Apigee for APIs | Existing systems stay the source of truth |
| Analytics | Outcomes, ablations, false-alarm tracking; Looker chip_cs Handoffs baseline | BigQuery + Looker | The value case measured, not assumed |
| Learning loop | Outcome Collector, Calibrator, Red Team (GPU spot), Model Steward | Vertex AI Pipelines or GKE CronJobs; Vertex AI Model Registry | Versioned models, reproducible runs |
| Observability | Agent traces, metrics, logs | LangSmith (self-hosted on GKE or SaaS with redaction), OpenTelemetry to Cloud Trace / Monitoring / Logging | Every decision explainable after the fact |
| Delivery | Images, deployment | Artifact Registry, Cloud Build, Cloud Deploy (canary), Binary Authorization | Signed images, progressive rollout |
| Security | Identity, secrets, keys, perimeter | Workload Identity, Secret Manager, Cloud KMS/HSM, VPC Service Controls, Cloud DLP, Cloud Armor | Least privilege, no public endpoints |

### Cluster layout

- **Regional private GKE Standard cluster** in a Shared VPC, primary region (e.g. us-east4) and a warm standby
  region (e.g. us-central1). No public endpoints; Interconnect to the contact centre.
- **Node pools:** `system` (e2-standard-4); `cpu-agents` (n2-standard-8, autoscaled) for media gateway, agents, API
  gateway; `gpu-l4` (g2-standard-8, 1× NVIDIA L4, autoscaled) for Riva ASR and Triton; `gpu-llm` (optional, for NIM);
  `spot-gpu` for the Red Team and batch scoring.
- **Namespaces:** `shield-media`, `shield-asr`, `shield-models`, `shield-agents`, `shield-llm`, `shield-api`,
  `shield-learning`, `observability`.
- **Scaling:** agents scale on Pub/Sub backlog (KEDA); Triton and Riva scale on queue latency; PodDisruptionBudgets
  and multi-zone spread.

### Latency budget per caller turn (targets, to be load-tested)

| Step | Target |
|---|---|
| End of caller speech → final transcript (Riva streaming) | ≤ 300 ms |
| Voice Forensics (both models, one 4 s window, batched on L4) | ≤ 150 ms |
| Conversation Analyst, Verifier, Concierge (rules, in parallel) | ≤ 20 ms |
| Risk Arbiter + Supervisor policy | ≤ 10 ms |
| Push to the agent's screen | ≤ 100 ms |
| **Risk update on screen after the caller stops speaking** | **≤ 1 s** |
| LLM hint, cues, summary (asynchronous, never blocking) | ≤ 2 s |

### Resilience

Fail-safe by design: if any Shield component is down, the agent's screen shows "Shield unavailable: standard
verification" and the call proceeds as today. Shield never sits in the call's media path (it listens to a forked copy),
so it cannot drop a call.

## 8. Sizing and cost

The Excel sheet ("Sizing & cost") holds the formulas and the assumptions, all editable. Headline: the run cost grows
with peak concurrent calls (GPU for ASR and models), and **the payback stays inside a few weeks even if the run cost is
many times the team's $2,000-a-year estimate**, because the value ($2.28M a year from transfers in the brief) is three
orders of magnitude larger. The real driver of value is the share of transfers that arrive verified, which depends on
consented voiceprint enrolment; the sheet shows the sensitivity.

## 9. Prototype vs production

| Part | Prototype (this repo) | Production |
|---|---|---|
| Caller audio | Real audio (LibriSpeech humans, Chatterbox clone, Kokoro TTS), model scores stored per turn | Live audio fork |
| Voice models | Real: TitaNet-Large and Spectra-AASIST (live with `.venv-ml`) | Same models on Triton, challengers in shadow |
| Transcript | Scripted turns with timestamps | Streaming ASR (Riva Parakeet) |
| Telecom, accounts | Fictional accounts, 555 numbers, simulated CTI | CTI, reputation feeds, account risk store |
| Owner push, consent | Scripted events | Customer app push |
| Agents | LangGraph graph, LangChain tools, LangSmith tracing, human-approval interrupt | Same graph as a GKE service |
| LLM | Optional (any LangChain provider via `SHIELD_LLM`); rules fallback | Approved LLM (NIM or Vertex AI) |
| Learning loop | Runs on the stored evaluation (`reports/eval.json`) and replayed outcomes | Pipelines on BigQuery outcomes |

## 10. Decisions and approvals needed

- Tech Coach approval: NVIDIA NeMo/Riva/Triton/NIM, Hugging Face models (Spectra-AASIST; AASIST3 is pre-release),
  LangChain/LangGraph/LangSmith, and the LLM.
- Privacy and legal: voiceprint consent and retention (state biometric laws such as Illinois BIPA), audio retention for
  fraud cases.
- Model risk: the promotion rule and the false-alarm budget.
- Care operations: the routing rule, the agent-screen design, training.
- Pilot scope: one high-risk queue (SIM change and port-out) in shadow mode, measured against the Looker chip_cs
  Handoffs baseline.
