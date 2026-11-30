# Shield learning loop: weekly report (2026-11-28)

## Decisions vs outcomes
- 7/7 decisions match their outcome (replayed demo calls; ground truth as labels).

## Calibration (dev-clean to set, test-clean held out, phone line)
- Synthetic-voice threshold 0.5: 0.0% of real voices flagged (budget 1%); known generators caught: chatterbox_clone 100%, kokoro 100%, macos_say 100%.
- Proposed threshold 0.4: no gain, no change proposed.
- Voiceprint match line 0.7: 2 of 120 genuine phone clips fall below it (they get one identity question); closest impostor 0.637.

## Red team
- Known gap: Modern commercial AI voices (GPT, Gemini, Grok voice modes, consumer clone apps): today's detector caught 1 of 32 at zero false alarms (internal review, 16 clips x 2 channels)
- Known gap: A consumer-app clone in the SVP 'Real or clone?' test: detector 11 % synthetic (missed); the voiceprint caught it (0.30)
- Known gap: Evaluation is read speech through a simulated G.711 phone line; no AMR-NB/Opus, no packet loss yet

## Champion / challenger
- Challenger: Spectra-AASIST + AASIST3 ensemble, worst 4 s window (Jegan)
- PASS: Catches more fakes at the same false-alarm rate
- FAIL: Measured on held-out data
- FAIL: No regression on Shield's evaluation fakes
- NOT RUN: The 7 verified use cases still pass with the challenger
- FAIL: Tools approved (Tech Coach)
- **Decision: KEEP the champion; run the challenger in SHADOW**
- Next: Collect 30-50 consented phone conversations as a held-out real-voice set
- Next: Re-measure the challenger at the same false-alarm budget on that set
- Next: Ask the Tech Coach to approve AASIST3

_Limits: small read-speech sets, simulated G.711 phone line, known generators, replayed demo calls._
