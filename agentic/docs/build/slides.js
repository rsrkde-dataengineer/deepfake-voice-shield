// Three slides for phase 1: the design, the evidence + roadmap, and the models (ensemble, tuning, learning loops).
// Same dark look as the SVP opener.
//   cd agentic/docs/build && node slides.js        (demo numbers come from ../Shield_phase1.xlsx's source: data/ivr_samples.json)
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "../..");                       // agentic/
const SAMPLES = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "ivr_samples.json"), "utf8")).calls;
const OUT = process.env.OUT || path.join(ROOT, "docs", "Shield_phase1_slides.pptx");

const INK = "141414", RED = "E0161E", RED2 = "FF4D4D", WHITE = "FFFFFF", GRAY = "A8A6A0", SOFT = "D6D4CE";
const AMBER = "F5B83D", BLUE = "4FA8FF", GREEN = "3DDC97", CARD = "262625";
const W = 13.333, M = 0.7, R = W - M;
const txt = (s, text, o) => s.addText(text, { margin: 0, isTextBox: true, fontFace: "Arial", valign: "top", ...o });

function kicker(s, text) { txt(s, text, { x: M, y: 0.42, w: 8, h: 0.3, fontSize: 14, bold: true, color: GRAY, charSpacing: 4 }); }

function box(s, pres, x, y, w, h, title, body, o = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: o.fill || CARD },
    line: o.line || { type: "none" }, objectName: `box-${title}` });
  if (o.tag) {
    s.addText(o.tag, { shape: pres.shapes.ROUNDED_RECTANGLE, x: x + w - 1.12, y: y + 0.12, w: 1.0, h: 0.24,
      rectRadius: 0.08, fill: { color: o.tagColor }, color: INK, fontSize: 9, bold: true, align: "center",
      valign: "middle", margin: 0, fontFace: "Arial" });
  }
  txt(s, title, { x: x + 0.14, y: y + 0.1, w: w - (o.tag ? 1.35 : 0.28), h: 0.3, fontSize: 14, bold: true,
    color: o.titleColor || WHITE, valign: "middle" });
  txt(s, body, { x: x + 0.14, y: y + 0.46, w: w - 0.28, h: h - 0.52, fontSize: 11.5, color: SOFT, ...(o.bodyOpts || {}) });
}

function arrow(s, pres, x1, y1, x2, y2, o = {}) {
  const up = y2 < y1, left = x2 < x1;
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    line: { color: o.color || GRAY, width: o.width || 1.75, dashType: o.dash || "solid",
      ...((up || left) ? { beginArrowType: "triangle" } : { endArrowType: "triangle" }) } });
  if (o.label) txt(s, o.label, { x: o.lx, y: o.ly, w: o.lw || 1.6, h: 0.4, fontSize: 10, color: o.color || GRAY,
    align: o.align || "left" });
}

const bullets = (items, gap = 6) => items.map((t, i, a) => ({ text: t,
  options: { breakLine: i < a.length - 1, paraSpaceAfter: gap } }));

// ---- slide 1: the design ---------------------------------------------------------------------------------------
function slide1(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "PHASE 1 · THE DESIGN");
  txt(s, [{ text: "Catch the deepfake " }, { text: "where Shield can hear it", options: { color: RED2 } }],
    { x: M, y: 0.74, w: R - M, h: 0.6, fontSize: 28, bold: true, color: WHITE });

  const cols = [[1.35, 3.25, "THE CALLER MEETS"], [4.95, 4.15, "WHERE SHIELD LISTENS"], [9.4, R - 9.4, "AN AI VOICE IS"]];
  cols.forEach(([x, w, t]) => txt(s, t, { x, y: 1.5, w, h: 0.25, fontSize: 10, bold: true, color: GRAY, charSpacing: 2 }));
  const rows = [
    ["A", BLUE, "Voice IVR, Shield is sure", "the caller answers the IVR (~15 s)", "IVR check", "on the caller's answer: decided in the IVR",
      "Contained in the IVR", "no self-service; to the fraud desk with the card"],
    ["B", AMBER, "Keypad IVR", "touch-tone only: the IVR hears no voice", "Agent check", "the first 15 s of the caller's speech with the agent",
      "Contained during the call", "the card turns red; agent transfers to the fraud desk"],
    ["C", GREEN, "Voice IVR, not sure", "< 4 s of speech, spoof 50–70 % or weak voiceprint", "Both: listen longer",
      "agent check on everything heard (IVR answer + 15 s)", "Contained during the call", "the card turns red; agent transfers to the fraud desk"],
  ];
  rows.forEach(([tag, col, t1, b1, t2, b2, t3, b3], i) => {
    const y = 1.82 + i * 1.05, h = 0.95;
    s.addText(tag, { shape: pres.shapes.OVAL, x: M, y: y + 0.18, w: 0.5, h: 0.5, fill: { color: col }, color: INK,
      fontSize: 18, bold: true, align: "center", valign: "middle", margin: 0, fontFace: "Arial" });
    box(s, pres, 1.35, y, 3.25, h, t1, b1, { bodyOpts: { fontSize: 11 } });
    box(s, pres, 4.95, y, 4.15, h, t2, b2, { line: { color: col, width: 1.5 }, bodyOpts: { fontSize: 11 } });
    box(s, pres, 9.4, y, R - 9.4, h, t3, b3, { titleColor: RED2, line: { color: RED, width: 1 }, bodyOpts: { fontSize: 11 } });
    arrow(s, pres, 4.6, y + h / 2, 4.95, y + h / 2);
    arrow(s, pres, 9.1, y + h / 2, 9.4, y + h / 2);
  });

  const y2 = 5.3, h2 = 0.95, w2 = 2.75, gap = (R - M - 4 * w2) / 3;
  txt(s, "INSIDE EVERY CHECK: THE SAME AGENTS AND RULES", { x: M, y: 5.0, w: 8, h: 0.25, fontSize: 10, bold: true,
    color: GRAY, charSpacing: 2 });
  const agents = [
    ["Orchestrator", "Rules: where to listen, which agent runs next", SOFT],
    ["Synthetic Voice Agent", "Spectra-AASIST: a real human voice? Always first", BLUE],
    ["Similarity Agent", "NVIDIA TitaNet: the holder? Only if not clearly AI", BLUE],
    ["Recommendation Agent", "Decision table + checked LLM story; card, token", AMBER],
  ];
  agents.forEach(([t, b, tc], i) => {
    const x = M + i * (w2 + gap);
    box(s, pres, x, y2, w2, h2, t, b, { line: { color: tc, width: 1 }, bodyOpts: { fontSize: 10.5 } });
    if (i) arrow(s, pres, x - gap, y2 + h2 / 2, x, y2 + h2 / 2);
  });
  txt(s, [
    { text: "PROCEED ", options: { bold: true, color: GREEN } }, { text: "verified · " },
    { text: "ESCALATE ", options: { bold: true, color: RED2 } }, { text: "AI voice · " },
    { text: "VERIFY ", options: { bold: true, color: AMBER } }, { text: "someone else or not sure · " },
    { text: "CONSENT ", options: { bold: true, color: BLUE } }, { text: "declared AI assistant · " },
    { text: "CHECKING ", options: { bold: true, color: WHITE } }, { text: "listening, hold changes · never hang up" },
  ], { x: M, y: 6.55, w: R - M, h: 0.4, fontSize: 12, color: SOFT });
  s.addNotes("The comment we got: stop the deepfake in the IVR when the IVR is voice based; when it is keypad based, "
    + "stop it during the agent conversation; when the IVR is not sure, do both. That is exactly the design. A: in a "
    + "voice IVR the caller's ~15 s answer is checked in the IVR, and a clear AI voice never reaches an agent: it goes "
    + "to the fraud desk with the card, never hung up. B: a keypad IVR hears no voice, so Shield checks the first 15 "
    + "seconds with the care agent, whose card says CHECKING until then. C: if the IVR heard less than 4 seconds, or "
    + "the score is in the grey zone, Shield listens longer with the agent and decides on everything it heard. Same "
    + "three agents and the same rules in both places; the orchestrator only decides where to listen.");
}

// ---- slide 2: evidence + roadmap --------------------------------------------------------------------------------
function slide2(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "PHASE 1 · EVIDENCE AND NEXT STEPS");
  txt(s, [{ text: "Seven calls, three IVR paths, " }, { text: "the same right answers", options: { color: RED2 } }],
    { x: M, y: 0.74, w: R - M, h: 0.6, fontSize: 28, bold: true, color: WHITE });

  const rows = [
    ["Genuine customer", "genuine_customer", "PROCEED", GREEN],
    ["Genuine, new number abroad", "genuine_new_number", "PROCEED", GREEN],
    ["Voice clone of the holder", "voice_clone", "ESCALATE", RED2],
    ["AI bill-negotiation bot", "ai_negotiator", "ESCALATE", RED2],
    ["Human impostor", "human_impersonator", "VERIFY", AMBER],
    ["Human bill negotiator", "human_negotiator", "VERIFY", AMBER],
    ["Customer's AI assistant", "ai_assistant", "CONSENT", BLUE],
  ];
  const sim = { voice_clone: 1, ai_negotiator: 1, ai_assistant: 1 };   // similarity skipped (clearly AI)
  const hdr = ["Caller", "Spoof", "Voiceprint", "Shield"].map((t) => ({ text: t, options: { bold: true, color: GRAY,
    fill: { color: CARD }, fontSize: 11 } }));
  const body = rows.map(([label, id, action, col]) => {
    const c = SAMPLES[id];
    return [{ text: label }, { text: `${Math.round(c.spoof_probability * 100)} %` },
      { text: sim[id] ? "skipped" : c.voice_similarity.toFixed(2), options: { color: sim[id] ? GRAY : SOFT } },
      { text: action, options: { bold: true, color: col } }];
  });
  s.addTable([hdr, ...body], { x: M, y: 1.7, w: 6.4, colW: [2.9, 1.0, 1.25, 1.25], fontFace: "Arial", fontSize: 12,
    color: SOFT, border: { type: "solid", pt: 0.5, color: "3A3A38" }, rowH: 0.36, valign: "middle" });
  txt(s, "Same action on all three paths (voice IVR, a 3 s answer, keypad): 21 of 21, asserted by the tests. A clear "
    + "AI voice is contained in the IVR on path A and during the agent call on B and C. Spectra-AASIST + NVIDIA TitaNet "
    + "on each call's real audio (LibriSpeech humans, a Chatterbox clone, Kokoro TTS), < 1 s per check. Held-out "
    + "test: 0 of 120 real phone voices flagged, all 82 fakes caught. Small read-speech sets, known generators: not "
    + "production accuracy.", { x: M, y: 4.62, w: 6.4, h: 1.0, fontSize: 10.5, color: GRAY });

  const x2 = 7.45, w2 = R - x2;
  box(s, pres, x2, 1.7, w2, 1.3, "Guardrails", bullets(["The LLM never decides: the action comes from the table",
    "Story must state the action; no 'verified' unless PROCEED; never 'hang up'",
    "Shield down → calls run as today"], 3), { bodyOpts: { fontSize: 11 } });
  box(s, pres, x2, 3.15, w2, 1.95, "Roadmap", [
    { text: "Phase 1  ", options: { bold: true, color: WHITE } }, { text: "3 agents in the IVR and the first 15 s with the agent · pilot on option 7", options: { breakLine: true } },
    { text: "Phase 2  ", options: { bold: true, color: WHITE } }, { text: "in-call checks: conversation analyst, liveness challenge, caller-ID risk (built: 8-agent version)", options: { breakLine: true } },
    { text: "Phase 3  ", options: { bold: true, color: WHITE } }, { text: "learning loop; AASIST3 ensemble promoted only after a held-out test and approval" },
  ], { bodyOpts: { fontSize: 11, paraSpaceAfter: 5 } });
  box(s, pres, x2, 5.25, w2, 1.65, "The ask", bullets(["IVR team: option 7 sends the caller's answer; contact centre: an audio fork of the first 15 s",
    "Tech Coach: approve the models and one LLM for the story", "4-week shadow pilot on GKE, then a live pilot"], 4),
  { line: { color: RED, width: 1.5 }, bodyOpts: { fontSize: 11.5 } });
  txt(s, "Business case (submitted): 60–90 s saved per verified transfer, ~76,000 agent hours, ~$2.2M a year.",
    { x: M, y: 5.85, w: 6.4, h: 0.5, fontSize: 12, bold: true, color: WHITE });
  s.addNotes("Every number on the table is a real model run on the call's audio; tests in agentic/tests assert all "
    + "seven outcomes. The clone matched the voiceprint at 0.79, which is why the synthetic agent goes first. Phase 2 "
    + "is already built as the 8-agent version (git tag agentic-8-agent-snapshot). Limits: small read-speech sets, "
    + "G.711 only, known generators; today's detector caught only 1 of 32 modern commercial AI voices, which is why "
    + "the ensemble is the first phase-3 challenger and why VERIFY uses the owner's phone, not the voice.");
}

// ---- slide 3: the models, how we tuned them, the learning loops -------------------------------------------------
// Measured on the phone line (8 kHz G.711). Sources: reports/eval.json (held-out LibriSpeech); the 103-voice run and the
// few-shot check of 7 Dec 2026 (svp/voice_library.py, svp/fewshot_check.py); the ensemble review (svp/jegan_*.py).
// The detailed design is page 4 of ../Shield_phase1_architecture.drawio (drawio_gen.py page_models).
function slide3(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "PHASE 1 · MODELS, TUNING, LEARNING LOOPS");
  txt(s, [{ text: "How the models decide, " }, { text: "and how they learn", options: { color: RED2 } }],
    { x: M, y: 0.74, w: R - M, h: 0.6, fontSize: 28, bold: true, color: WHITE });

  const y0 = 1.8, w1 = 3.3, w2 = 4.5, gap = 0.25;
  const c1 = M, c2 = c1 + w1 + gap, c3 = c2 + w2 + gap, w3 = R - c3;
  const head = (t, x, w) => txt(s, t, { x, y: 1.5, w, h: 0.25, fontSize: 10, bold: true, color: GRAY, charSpacing: 2 });
  const card = (x, y, w, h, color, name) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08,
    fill: { color: CARD }, line: { color, width: 1 }, objectName: name });

  // column 1: how the ensemble works (4 steps), then the voiceprint
  head("HOW THE ENSEMBLE WORKS", c1, w1);
  [["Slice into 4 s windows", "2 s apart; silence dropped first"],
   ["Both detectors score each", "Spectra-AASIST + AASIST3"],
   ["Keep the worst window", "one fake-sounding moment is enough"],
   ["Either below the line: AI", "the line is the tuned threshold"]].forEach(([t, b], i) => {
    const y = y0 + i * 0.72;
    card(c1, y, w1, 0.6, BLUE, `step-${i + 1}`);
    s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: c1 + 0.12, y: y + 0.14, w: 0.32, h: 0.32, fill: { color: BLUE },
      color: INK, fontSize: 12, bold: true, align: "center", valign: "middle", margin: 0, fontFace: "Arial" });
    txt(s, t, { x: c1 + 0.56, y: y + 0.07, w: w1 - 0.64, h: 0.25, fontSize: 12, bold: true, color: WHITE });
    txt(s, b, { x: c1 + 0.56, y: y + 0.33, w: w1 - 0.64, h: 0.22, fontSize: 10, color: SOFT });
    if (i) arrow(s, pres, c1 + w1 / 2, y - 0.12, c1 + w1 / 2, y, { color: BLUE, width: 1.25 });
  });
  box(s, pres, c1, 4.72, w1, 1.03, "Plus: TitaNet voiceprint",
    "NVIDIA's speaker model: is it the account holder? Compares the voice with the one recording on file; a match at 0.70 or more.",
    { line: { color: BLUE, width: 1 }, bodyOpts: { fontSize: 10.5 } });

  // column 2: the hyper-parameters we tuned
  head("HYPER-PARAMETER TUNING", c2, w2);
  const th = (t) => ({ text: t, options: { bold: true, color: GRAY, fill: { color: CARD } } });
  const tuned = [
    ["How windows combine", "10 ways: mean, worst, 2nd-worst; each model or both", "Worst window, either model"],
    ["Ensemble line", "6 lines, then fixed at 0, 1, 2 and 5 % of real voices flagged", "−3.54: 0 of 240 real voices flagged"],
    ["AI-voice line", "0.05 to 0.95, at most 1 % of real voices flagged", "0.5 kept; AI at 70 %, not sure 50–70 %"],
    ["Voiceprint line", "same vs other speakers, clean and phone line", "Match ≥ 0.70: 0 of 2,280 impostors pass"],
    ["Few-shot head", "XLS-R layers 4–8, 4 s windows, C = 0.05", "Trains in seconds on our samples"],
  ].map(([k, tried, chosen]) => [{ text: k, options: { bold: true, color: WHITE } }, { text: tried },
    { text: chosen, options: { color: WHITE } }]);
  s.addTable([[th("Knob"), th("What we tried"), th("Chosen")], ...tuned], { x: c2, y: y0, w: w2, colW: [1.1, 1.85, 1.55],
    fontFace: "Arial", fontSize: 9.5, color: SOFT, border: { type: "solid", pt: 0.5, color: "3A3A38" },
    rowH: [0.3, 0.52, 0.52, 0.52, 0.52, 0.52], valign: "middle", margin: [2, 5, 2, 5] });
  card(c2, 4.95, w2, 0.8, RED, "tuning-rule");
  txt(s, [{ text: "The rule: ", options: { bold: true, color: WHITE } },
    { text: "set on one set of voices (dev-clean), measured on voices it never saw (test-clean), through an 8 kHz phone " +
            "line. Real callers come first: a setting that flags them doesn't ship." }],
    { x: c2 + 0.14, y: 5.03, w: w2 - 0.28, h: 0.66, fontSize: 10.5, color: SOFT, valign: "middle" });

  // column 3: the few-shot learning loops
  head("FEW-SHOT LEARNING LOOPS", c3, w3);
  box(s, pres, c3, y0, w3, 1.78, "Synthetic voice", [
    { text: "A small classifier on frozen XLS-R features, trained on our AI samples in seconds.",
      options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "Caught ", options: { bold: true, color: GREEN } },
    { text: "97 of 98, even from tools it never saw.", options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "But ", options: { bold: true, color: RED2 } },
    { text: "it flagged 5–8 of 120 real readers and 1–2 of our 4 real voices.", options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "Not shipped: ", options: { bold: true, color: WHITE } }, { text: "next, retrain with consented real phone calls." },
  ], { tag: "TESTED", tagColor: AMBER, line: { color: AMBER, width: 1 }, bodyOpts: { fontSize: 10.5 } });
  box(s, pres, c3, 3.7, w3, 1.4, "TitaNet voiceprint", [
    { text: "One-shot by design: one recording on file is the voiceprint; a new customer needs no retraining.",
      options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "Loop: ", options: { bold: true, color: WHITE } },
    { text: "re-check the 0.70 line weekly; refresh the voiceprint after verified calls (proposed)." },
  ], { tag: "IN USE", tagColor: GREEN, line: { color: GREEN, width: 1 }, bodyOpts: { fontSize: 10.5 } });
  card(c3, 5.22, w3, 0.53, RED, "weekly-loop");
  txt(s, [{ text: "Every week: ", options: { bold: true, color: WHITE } },
    { text: "outcomes → calibrate → red team → challenger in shadow → people approve" }],
    { x: c3 + 0.14, y: 5.26, w: w3 - 0.28, h: 0.45, fontSize: 10, color: SOFT, valign: "middle" });

  // the numbers, then the limits
  const tiles = [["80/98", "AI voices caught today · 0 of 4 real flagged", WHITE],
                 ["98/98", "ensemble · but 1 of 4 real voices flagged", AMBER],
                 ["86/98", "ensemble at the safe line · 0 of 4 real flagged", GREEN],
                 ["97/98", "few-shot, unseen tools · false alarms too high", AMBER]];
  const tw = (R - M - 3 * 0.2) / 4;
  tiles.forEach(([n, label, col], i) => {
    const x = M + i * (tw + 0.2);
    card(x, 5.95, tw, 0.62, "3A3A38", `tile-${i + 1}`);
    txt(s, n, { x: x + 0.14, y: 5.99, w: 1.1, h: 0.54, fontSize: 20, bold: true, color: col, valign: "middle" });
    txt(s, label, { x: x + 1.22, y: 5.99, w: tw - 1.32, h: 0.54, fontSize: 9.5, color: SOFT, valign: "middle" });
  });
  txt(s, "Phone line (8 kHz G.711), the 103 voices we collected: 98 AI from 8 tools, 4 real. Small sets made by our team; " +
    "read speech in the held-out tests. Not production accuracy.", { x: M, y: 6.72, w: R - M, h: 0.3, fontSize: 10,
    color: GRAY });
  s.addNotes("Two models do the listening. Spectra-AASIST asks: is this a real human voice? NVIDIA TitaNet asks: is it "
    + "the account holder? The ensemble we are testing adds a second detector, AASIST3: the call is cut into 4-second "
    + "windows, both detectors score every window, and one fake-sounding window is enough. It catches all 98 AI voices "
    + "we collected, but it also flagged one of our four real recordings, so it runs in shadow until we have real phone "
    + "calls to set its line. Every threshold was set on one set of voices and measured on voices it never saw, through "
    + "a phone line. Few-shot: a small classifier trained on our own samples caught 97 of 98 even from tools it had "
    + "never seen, but it flagged too many real people, so we did not ship it. TitaNet is one-shot by design: one "
    + "recording on file is the voiceprint. Details: page 4 of the architecture diagram.");
}

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Deepfake Voice Shield phase 1";
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
const only = (n) => !process.env.ONLY || process.env.ONLY.split(",").includes(String(n));   // ONLY=3 builds slide 3 alone
if (only(1)) slide1(pres);
if (only(2)) slide2(pres);
if (only(3)) slide3(pres);
pres.writeFile({ fileName: OUT }).then(() => console.log("wrote", OUT));
