# Deepfake Voice Shield: hyper-parameter tuning

- **Scope:** phase 1 models: Spectra-AASIST (synthetic voice), NVIDIA TitaNet-Large (voiceprint), the AASIST3 ensemble
  challenger and the few-shot detector.
- **Status:** champion settings are in use in phase 1. The ensemble and the few-shot detector are measured, not shipped.
- **Last measured:** 7 Dec 2026.
- **Data:** open data (LibriSpeech) and voices the team collected. No customer data.

## 1. Summary

We did not retrain the AI models. We tuned the settings around them: where to draw each alarm line, and how to combine
the scores from short pieces of a call. Each setting was chosen on one set of voices and then checked on voices the
models had never heard, on clean audio and on a simulated phone line.

One rule decided every choice: **real customers come first**. We fixed in advance how many real voices may be flagged
(at most 1 %, ideally 0), and took the setting that catches the most AI voices within that limit.

Result on the phone line, on the 103 voices we collected:

| Setup | AI voices caught | Real voices flagged | Decision |
|---|---|---|---|
| Today (champion, line 0.5) | 80 of 98 | 0 of 4 | In use |
| Ensemble challenger, published line 0 | 98 of 98 | 1 of 4 | Shadow only: breaks the rule |
| Ensemble challenger, safe line -3.54 | 86 of 98 | 0 of 4 | Candidate for a shadow pilot |
| Few-shot detector | 97 of 98 (tools it never saw) | 1-2 of 4 | Not shipped: too many false alarms |

## 2. What a hyper-parameter means here

A detector gives a score. A hyper-parameter is a setting that turns scores into a decision, like the sensitivity dial on
a smoke alarm:

- Too sensitive, and the alarm goes off when you make toast: real customers get extra checks.
- Too relaxed, and it misses the fire: an AI voice gets through.

The model weights stay as published. What we tuned:

1. How a call is cut into pieces and how the pieces are combined.
2. The alarm line for each detector.
3. The policy bands that turn scores into an action.
4. The voiceprint match lines.
5. The settings of the small few-shot classifier.

## 3. Data used

| Set | What it is | Used for |
|---|---|---|
| LibriSpeech dev-clean | Real read speech plus AI voices made from it (Chatterbox clones, Kokoro, macOS voices) | Setting the lines |
| LibriSpeech test-clean | 40 speakers: 120 real clips, 82 AI clips (32 clones, 32 Kokoro, 18 macOS). Never used to set anything | Held-out check |
| Modern AI clips | 16 GPT, Gemini, Grok and voice-cloning-app clips | Ensemble tuning (in-sample, so optimistic) |
| Our 103 voices | 98 AI voices from 8 tools, 4 real recordings, 1 clip of unconfirmed source | Final check, and the SVP demo |

Every clip was scored on two channels:

| Channel | How it is made |
|---|---|
| Clean | The recording at 16 kHz, the rate both models expect |
| Phone line | Simulated call: down to 8 kHz, through the G.711 phone codec, back up to 16 kHz for the models |

## 4. Method

1. **Split before tuning.** Lines are set on dev-clean only. Test-clean is touched once, to report the result.
2. **Fix the false-alarm budget first.** At most 1 % of real voices flagged; 0 % for the "safe" line.
3. **Search, then pick.** For each setting, try a range of values, keep those within the budget, and pick the one that
   catches the most AI voices.
4. **Check both channels.** A setting must hold on clean audio and on the phone line.
5. **Group by voice.** In the few-shot check one voice is never in both training and test, and each AI tool is held out
   in turn (leave-one-maker-out), so we measure tools the classifier has never seen.
6. **Report the limits** with every number (section 7).

## 5. What we tuned

### 5.1 Synthetic voice today (champion): Spectra-AASIST

| Setting | What we searched | Chosen | Why |
|---|---|---|---|
| Score to probability | Mapping of the model's bona-fide logit | p = sigmoid(-1.140625 - mean logit) over ~4 s windows | Matches the model card; revision pinned (eb65c26) |
| Alarm line | 0.05 to 0.95 in 0.05 steps; lowest line with at most 1 % of real voices flagged | 0.50 kept | 0 % of real voices flagged and every known generator caught. A lower line (0.40) gave no extra catches |
| Policy bands | An "unsure" band above the line, so a borderline voice is heard longer instead of escalated | AI voice at 0.70 or more; unsure 0.50-0.70; human below 0.50 | Same action as before on 21 of 21 demo call paths |
| Minimum speech | How much speech before deciding | 4 s | First reliable decision; the replay re-decides every 2 s |

Held-out result (test-clean, phone line): 0 of 120 real voices flagged, 82 of 82 AI voices caught.

### 5.2 Voiceprint: NVIDIA TitaNet-Large

The voiceprint is one-shot: one recording on file per customer, no training. We tuned the match lines.

| Setting | What we searched | Chosen | Why |
|---|---|---|---|
| Match line | Score ranges for same speaker vs other speakers, clean and phone | 0.70 or more = the account holder | Same speaker scored at least 0.74 clean (0.72 phone) on dev-clean |
| Not-holder line | Same ranges | 0.55 or less = someone else | Other speakers scored at most 0.51 clean (0.62 phone) |
| In between | | 0.55-0.70 = weak match | Gets one identity question |

Held-out result (test-clean, phone line):

- Equal error rate 0.7 %.
- 0 of 2,280 same-gender impostor pairs accepted (closest score 0.64).
- 2 of 120 genuine clips fall below 0.70; those customers would get one identity question.
- 97 % of AI clones match the voiceprint. That is why the synthetic-voice check runs first.

### 5.3 Ensemble challenger: Spectra-AASIST + AASIST3

How it works: the call is cut into 4.04 s windows every 2.02 s (silence removed first). Both models score every window.
For each model we keep the worst (most fake-sounding) window. If either model's worst window is below the line, the
voice is called AI.

| Setting | What we searched | Chosen | Why |
|---|---|---|---|
| Windows | Ported exactly from the published design: 4.04 s windows, 2.02 s hop, RMS silence gate, pre-emphasis | As published | Reproduced the published scores |
| How windows combine | 10 ways: mean, worst, second-worst per model; worst of both; mean of both; per-window average | Worst window, either model | Catches the most AI voices. It also raises the most false alarms, which the line then controls |
| Alarm line | 0, -0.5, -1.0, -1.14, -1.5, -2.0; then lines that flag exactly 0, 1, 2 and 5 % of dev real voices | -3.54 (safe, 0 %); -2.50 (1 %); 0 (published) | See the table below |

Where to put the line (held-out real voices = 120 test-clean clips on 2 channels = 240):

| Detector and line | Real voices flagged | Modern AI clips caught |
|---|---|---|
| Today, 0.5 | 0 of 240 | 5 of 32 |
| Ensemble, line 0 (published) | 23 of 240 | 32 of 32 |
| Ensemble, line -2.50 (1 % budget) | 1 of 240 | 28 of 32 |
| Ensemble, line -3.54 (0 % budget) | 0 of 240 | 18 of 32 |

The 32 modern clips are 16 clips on 2 channels, and they were used in tuning, so these catch rates are optimistic.
AASIST3 is a pre-release model and needs Tech Coach approval before use.

### 5.4 Few-shot detector (tested, not shipped)

Goal: learn a new AI tool from a handful of examples, without retraining a big model.

| Setting | What we searched | Chosen |
|---|---|---|
| Features | Layers of a frozen XLS-R 300M speech model | Layers 4-8 averaged |
| Pooling | Window size and statistics | Mean and standard deviation per 4 s window, up to 12 windows |
| Classifier | Logistic regression strength | C = 0.05 (strong regularisation), balanced classes, standard scaling |
| Validation | How to avoid leaks | Leave one AI tool out; 5-fold split grouped by voice |

Result: it caught 97 of 98 AI voices, including tools it had never seen, and trains in seconds. But it flagged 5-8 of 120
real LibriSpeech readers and 1-2 of our 4 real recordings. That breaks the rule, so it is not shipped. It needs real
phone conversations, recorded with consent, to learn what real callers sound like.

### 5.5 Other settings

| Setting | Chosen | Checked by |
|---|---|---|
| Live replay timing | First decision at 4 s, then every 2 s, up to 45 s | 103 voices replayed; final score within 2 points of the Evidence page for all but one |
| Product fusion (Streamlit) | Weighted log-odds of 7 signals; gain 1.4, bias -0.2; bands 40 / 80 | The 7 verified demo calls (automated tests) |

## 6. Results on both channels (our 103 voices)

| | Clean, 16 kHz | Phone line, 8 kHz |
|---|---|---|
| AI voices caught today | 83 of 98 | 80 of 98 |
| Ensemble, line 0 | 98 of 98 | 98 of 98 |
| Ensemble, safe line -3.54 | 80 of 98 | 86 of 98 |
| Real voices flagged: today / ensemble line 0 / safe line | 0 / 1 / 0 of 4 | 0 / 1 / 0 of 4 |

On held-out LibriSpeech both channels catch 82 of 82 AI clips and flag 0 of 120 real clips. The phone line costs a
little: 3 more AI voices missed today, and impostors score closer to the match line (highest 0.64 vs 0.52 clean).

## 7. Limits

- Small sets made by the team; read speech in the held-out tests. **Not production accuracy.**
- The phone line is simulated (G.711). Not yet tested: real carrier audio, AMR-NB, Opus, packet loss.
- Known generators only in the held-out set; the modern clips were used for ensemble tuning (in-sample).
- Only 4 real recordings of our own; one real-voice false alarm changes a rate by 25 points.

## 8. Decisions and next steps

| Decision | Status |
|---|---|
| Keep Spectra-AASIST at 0.50, policy bands 0.50 / 0.70 | In use (phase 1) |
| Keep the voiceprint lines 0.55 / 0.70 | In use (phase 1) |
| Ensemble challenger | Shadow only, at the safe line -3.54; needs Tech Coach approval for AASIST3 |
| Few-shot detector | Not shipped |

Next:

1. Collect real phone conversations, recorded with consent, and re-set the lines on them.
2. Run the ensemble at the safe line in shadow during a pilot (it scores, but does not decide).
3. Test real carrier audio and the AMR-NB and Opus codecs.
4. Weekly learning loop: outcomes, re-check the lines (1 % false-alarm budget), red team, champion vs challenger, and a
   person approves any change.

## 9. Where it is in the code

| What | File |
|---|---|
| Held-out evaluation (both models, both channels) | scripts/evaluate.py, output reports/eval.json |
| Phase 1 policy lines | agentic/shield/policy.py |
| Ensemble: port, sweep, line trade-off | svp/jegan_ensemble_check.py, svp/jegan_sweep.py, svp/jegan_tradeoff.py |
| Few-shot check | svp/fewshot_check.py |
| 103-voice scoring and live replay | svp/voice_library.py, svp/voice_timeline.py |
| Product fusion | vshield/fusion.py |
| Diagram of all of this | agentic/docs/Shield_phase1_architecture.drawio, tab 4 |
