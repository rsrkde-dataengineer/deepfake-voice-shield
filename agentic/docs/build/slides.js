// Two slides for phase 1: the design, and the evidence + roadmap. Same dark look as the SVP opener.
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
  txt(s, [{ text: "Three agents behind the IVR: " }, { text: "bots stopped at the door", options: { color: RED2 } }],
    { x: M, y: 0.74, w: R - M, h: 0.6, fontSize: 28, bold: true, color: WHITE });

  const y1 = 1.75, h1 = 1.25;
  box(s, pres, M, y1, 2.35, h1, "Caller and IVR", bullets(["Presses 7 (save desk)",
    "Repeats a phrase + says why: ~15 s of voice"]));
  box(s, pres, 3.35, y1, 2.25, h1, "IVR API", bullets(["POST /ivr/screen", "sample, caller ID, account"]),
    { tag: "RULES", tagColor: SOFT });
  box(s, pres, 5.9, y1, 2.45, h1, "Orchestrator", bullets(["Rules, not an LLM", "Synthetic first; similarity only if "
    + "the voice is not clearly AI"]), { tag: "RULES", tagColor: SOFT, line: { color: WHITE, width: 1.5 } });
  arrow(s, pres, 3.05, y1 + h1 / 2, 3.35, y1 + h1 / 2);
  arrow(s, pres, 5.6, y1 + h1 / 2, 5.9, y1 + h1 / 2);

  const y2 = 3.45, h2 = 1.55;
  box(s, pres, M, y2, 3.4, h2, "Synthetic Voice Agent", bullets(["Spectra-AASIST: is it a real human voice?",
    "≥ 70 % AI voice → skip similarity", "50–70 % not sure → push confirmation"]), { tag: "ML MODEL", tagColor: BLUE });
  box(s, pres, 4.35, y2, 3.4, h2, "Similarity Agent", bullets(["NVIDIA TitaNet: is it the account holder?",
    "≥ 0.70 match → verified", "≤ 0.55 someone else → push to the owner"]), { tag: "ML MODEL", tagColor: BLUE });
  box(s, pres, 8.0, y2, R - 8.0, h2, "Recommendation Agent", bullets(["Decision table picks the action",
    "LLM writes the story (checked, template fallback)", "Handoff card + trust token"]),
  { tag: "LLM OPTIONAL", tagColor: AMBER });
  const seg = (x1, y1_, x2, y2_, color) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1_, y2_),
    w: Math.abs(x2 - x1), h: Math.abs(y2_ - y1_), line: { color: color || GRAY, width: 1.75 } });
  const bus = y1 + h1 + 0.22;                                  // orchestrator -> both agents
  seg(7.125, y1 + h1, 7.125, bus); seg(2.4, bus, 7.125, bus);
  arrow(s, pres, 2.4, bus, 2.4, y2, { label: "1. always first", lx: 2.5, ly: bus + 0.01 });
  arrow(s, pres, 6.05, bus, 6.05, y2, { label: "2. only if not clearly AI", lx: 6.15, ly: bus + 0.01, lw: 2.2 });
  arrow(s, pres, 7.75, y2 + h2 / 2, 8.0, y2 + h2 / 2);
  const low = y2 + h2 + 0.16;                                  // AI voice: straight to the recommendation
  seg(2.4, y2 + h2, 2.4, low, RED2); seg(2.4, low, 10.35, low, RED2);
  arrow(s, pres, 10.35, low, 10.35, y2 + h2, { color: RED2 });
  txt(s, "AI voice (≥ 70 %): similarity skipped", { x: 4.3, y: low + 0.04, w: 3.2, h: 0.2, fontSize: 10, color: RED2 });

  const y3 = 5.45, h3 = 1.5;
  box(s, pres, M, y3, 7.05, h3, "Outcomes for the care agent", [
    { text: "PROCEED ", options: { bold: true, color: GREEN } }, { text: "human voice + voiceprint match: no re-verification, also after a transfer", options: { breakLine: true } },
    { text: "ESCALATE ", options: { bold: true, color: RED2 } }, { text: "AI voice: no credits or changes; fraud desk (never hang up)", options: { breakLine: true } },
    { text: "VERIFY ", options: { bold: true, color: AMBER } }, { text: "someone else's voice, weak match or not sure: push to the owner's phone", options: { breakLine: true } },
    { text: "CONSENT ", options: { bold: true, color: BLUE } }, { text: "a customer's declared AI assistant: owner approves first" },
  ], { bodyOpts: { fontSize: 11.5, paraSpaceAfter: 3 } });
  box(s, pres, 8.0, y3, R - 8.0, h3, "Why this order", "A voice clone matches the voiceprint (ours: 0.79). So a voiceprint "
    + "pass alone would let it in: the synthetic check always runs first. Impostors are real humans: only the "
    + "voiceprint catches them.", { line: { color: RED, width: 1.5 } });
  s.addNotes("Phase 1 is deliberately small: one integration point (the IVR API), a rules orchestrator, two ML agents "
    + "and one recommendation agent. Models measure, rules decide, the LLM only explains, and the care agent acts. "
    + "Thresholds come from the calibration on held-out LibriSpeech over a G.711 phone line. The pilot screens IVR "
    + "option 7, the save desk, where bargaining bots ask for credits. If Shield is down, calls run as today.");
}

// ---- slide 2: evidence + roadmap --------------------------------------------------------------------------------
function slide2(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "PHASE 1 · EVIDENCE AND NEXT STEPS");
  txt(s, [{ text: "Seven calls, seven right answers: " }, { text: "real models on real audio", options: { color: RED2 } }],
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
  txt(s, "Spectra-AASIST + NVIDIA TitaNet on each call's 15 s sample (LibriSpeech humans, a Chatterbox clone, Kokoro "
    + "TTS), < 1 s per call. Held-out test: 0 of 120 real phone voices flagged, all 82 fakes caught. Small read-speech "
    + "sets, known generators: not production accuracy.", { x: M, y: 4.75, w: 6.4, h: 0.8, fontSize: 10.5, color: GRAY });

  const x2 = 7.45, w2 = R - x2;
  box(s, pres, x2, 1.7, w2, 1.3, "Guardrails", bullets(["The LLM never decides: the action comes from the table",
    "Story must state the action; no 'verified' unless PROCEED; never 'hang up'",
    "Shield down → calls run as today"], 3), { bodyOpts: { fontSize: 11 } });
  box(s, pres, x2, 3.15, w2, 1.95, "Roadmap", [
    { text: "Phase 1  ", options: { bold: true, color: WHITE } }, { text: "IVR screening, 3 agents · pilot on option 7", options: { breakLine: true } },
    { text: "Phase 2  ", options: { bold: true, color: WHITE } }, { text: "in-call checks: conversation analyst, liveness challenge, caller-ID risk (built: 8-agent version)", options: { breakLine: true } },
    { text: "Phase 3  ", options: { bold: true, color: WHITE } }, { text: "learning loop; AASIST3 ensemble promoted only after a held-out test and approval" },
  ], { bodyOpts: { fontSize: 11, paraSpaceAfter: 5 } });
  box(s, pres, x2, 5.25, w2, 1.65, "The ask", bullets(["IVR team: a test hook on option 7 that sends a 15 s sample",
    "Tech Coach: approve the models and one LLM for the story", "4-week shadow pilot on GKE, then a live pilot"], 4),
  { line: { color: RED, width: 1.5 }, bodyOpts: { fontSize: 11.5 } });
  txt(s, "Business case (submitted): 60–90 s saved per verified transfer, ~76,000 agent hours, ~$2.2M a year.",
    { x: M, y: 5.7, w: 6.4, h: 0.5, fontSize: 12, bold: true, color: WHITE });
  s.addNotes("Every number on the table is a real model run on the call's audio; tests in agentic/tests assert all "
    + "seven outcomes. The clone matched the voiceprint at 0.79, which is why the synthetic agent goes first. Phase 2 "
    + "is already built as the 8-agent version (git tag agentic-8-agent-snapshot). Limits: small read-speech sets, "
    + "G.711 only, known generators; today's detector caught only 1 of 32 modern commercial AI voices, which is why "
    + "the ensemble is the first phase-3 challenger and why VERIFY uses the owner's phone, not the voice.");
}

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Deepfake Voice Shield phase 1";
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
if (process.env.ONLY !== "2") slide1(pres);
if (process.env.ONLY !== "1") slide2(pres);
pres.writeFile({ fileName: OUT }).then(() => console.log("wrote", OUT));
