// Two slides for the SVP deck: the agentic architecture, and why it holds up.
// Same look as the SVP opener (svp/slides_build/slides.js) so they can be inserted after it.
//   cd agentic/docs/build && npm install && node slides.js          -> ../Shield_agentic_slides.pptx
//   ONLY=1 OUT=/tmp/s1.pptx node slides.js                            -> one slide only (for previews)
// Evidence: ../../reports/ablation.json (markers are read from it). Business figures: shield_agents/business.py.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "../..");                       // agentic/
const ablation = JSON.parse(fs.readFileSync(path.join(ROOT, "reports", "ablation.json"), "utf8"));
const OUT = process.env.OUT || path.join(ROOT, "docs", "Shield_agentic_slides.pptx");
const ONLY = process.env.ONLY ? Number(process.env.ONLY) : 0;

// SVP palette, plus four type colours for the agents (used only on small badges)
const INK = "141414", RED = "E0161E", RED2 = "FF4D4D", WHITE = "FFFFFF", GRAY = "A8A6A0", SOFT = "D6D4CE";
const AMBER = "F5B83D", BLUE = "4FA8FF", GREEN = "3DDC97", CARD = "262625";
const TYPES = { M: ["ML model", BLUE], R: ["Rules", SOFT], L: ["LLM optional", AMBER], P: ["Person", GREEN] };

// Business figures (python -m shield_agents.business, 2026-11-28)
const BIZ = { savings: "$2.28M", build: "$87.75k", agentic: "$32.75k", runFull: "$236k", paybackFull: "16",
              paybackHalf: "5", stress: "<6" };

const W = 13.333, M = 0.7, R = W - M;
const txt = (s, text, o) => s.addText(text, { margin: 0, isTextBox: true, fontFace: "Arial", valign: "top", ...o });

function kicker(s, text) {
  txt(s, text, { x: M, y: 0.42, w: 6, h: 0.3, fontSize: 14, bold: true, color: GRAY, charSpacing: 4 });
}

function card(s, pres, x, y, w, h, name, extra = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: CARD },
    line: extra.line || { type: "none" }, objectName: name });
}

function badges(s, pres, x, y, keys) {          // right-aligned type badges ending at x
  keys.forEach((k, i) => {
    const [, col] = TYPES[k];
    s.addText(k, { shape: pres.shapes.OVAL, x: x - (keys.length - i) * 0.29, y, w: 0.24, h: 0.24, fill: { color: col },
      color: INK, fontSize: 10, bold: true, align: "center", valign: "middle", margin: 0, fontFace: "Arial" });
  });
}

function agentBox(s, pres, { x, y, w, h, title, body, types, line, bodyOpts = {} }) {
  card(s, pres, x, y, w, h, `agent-${title}`, { line });
  txt(s, title, { x: x + 0.14, y: y + 0.09, w: w - 0.2 - types.length * 0.29, h: 0.28, fontSize: 13, bold: true,
    color: WHITE, valign: "middle" });
  badges(s, pres, x + w - 0.1, y + 0.11, types);
  txt(s, body, { x: x + 0.14, y: y + 0.4, w: w - 0.28, h: h - 0.46, fontSize: 11, color: SOFT, ...bodyOpts });
}

function arrow(s, pres, x1, y1, x2, y2, o = {}) {   // straight arrow; head at (x2, y2)
  const up = y2 < y1, left = x2 < x1;
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    line: { color: o.color || GRAY, width: o.width || 1.75, dashType: o.dash || "solid",
      ...((up || left) ? { beginArrowType: "triangle" } : { endArrowType: "triangle" }) } });
}

function colHead(s, text, x, w) {
  txt(s, text, { x, y: 1.68, w, h: 0.26, fontSize: 11, bold: true, color: GRAY, charSpacing: 1 });
}

// ---- slide 1: the architecture -------------------------------------------------------------------------------
function slide1(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "THE ARCHITECTURE");
  // legend, right-aligned on the kicker row
  const items = ["M", "R", "L", "P"], iw = [1.25, 0.9, 1.5, 1.0];
  let lx = R - iw.reduce((a, b) => a + b, 0);
  items.forEach((k, i) => {
    badges(s, pres, lx + 0.29, 0.45, [k]);
    txt(s, TYPES[k][0], { x: lx + 0.33, y: 0.44, w: iw[i] - 0.33, h: 0.26, fontSize: 11, color: SOFT, valign: "middle" });
    lx += iw[i];
  });
  txt(s, [{ text: "From one detector to " }, { text: "a team of AI agents", options: { color: RED2 } }],
    { x: M, y: 0.74, w: R - M, h: 0.6, fontSize: 30, bold: true, color: WHITE });

  // columns
  const top = 2.02, bot = 5.14, mid = (top + bot) / 2;
  const cx = M, cw = 1.5, gx = 2.53, gw = 1.72, px = 4.58, pw = 3.3, dx = 8.21, dw = 2.15, ex = 10.69, ew = R - 10.69;

  colHead(s, "INBOUND CALL", cx, cw);
  card(s, pres, cx, top, cw, bot - top, "callers");
  txt(s, "Caller", { x: cx + 0.14, y: top + 0.09, w: cw - 0.28, h: 0.28, fontSize: 13, bold: true, color: WHITE,
    valign: "middle" });
  txt(s, ["Genuine customer", "Voice clone", "Human impersonator", "AI negotiator bot", "Customer's AI assistant"]
    .map((t, i, a) => ({ text: t, options: { breakLine: i < a.length - 1, paraSpaceAfter: 9 } })),
  { x: cx + 0.14, y: top + 0.5, w: cw - 0.24, h: bot - top - 0.6, fontSize: 12, color: SOFT });

  colHead(s, "BEFORE ANSWER", gx, gw + 0.2);
  agentBox(s, pres, { x: gx, y: top, w: gw, h: bot - top, title: "Gatekeeper", types: ["R"],
    body: ["Caller-ID and line reputation", "Account risk flags", "High-risk request: SIM change or porting out",
      "Sets the starting risk and the queue"].map((t, i, a) => ({ text: t,
      options: { breakLine: i < a.length - 1, paraSpaceAfter: 9 } })) });

  // the live-call group with the four specialists
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: px, y: 1.6, w: pw, h: 3.66, rectRadius: 0.12,
    fill: { color: WHITE, transparency: 96 }, line: { color: "5A5955", width: 1, dashType: "dash" },
    objectName: "live-call-group" });
  txt(s, "EVERY TURN · IN PARALLEL", { x: px + 0.15, y: 1.68, w: pw - 0.3, h: 0.26, fontSize: 11,
    bold: true, color: GRAY, charSpacing: 1 });
  const spec = [
    ["Voice Forensics", [{ text: "NVIDIA TitaNet voiceprint +", options: { breakLine: true } },
      { text: "Spectra-AASIST deepfake detector" }], ["M"]],
    ["Conversation Analyst", "Bot timing, negotiation script, pressure, AI self-disclosure", ["R", "L"]],
    ["Verifier", "Liveness phrase · account-history question · the owner's 'Not me' tap", ["R"]],
    ["Concierge", "Consent push for a customer's AI assistant, with a limited scope", ["R"]],
  ];
  spec.forEach(([t, b, ty], i) => agentBox(s, pres, { x: px + 0.15, y: top + i * 0.8, w: pw - 0.3, h: 0.72,
    title: t, body: b, types: ty, bodyOpts: { y: top + i * 0.8 + 0.34, h: 0.36 } }));

  colHead(s, "DECIDE", dx, dw);
  agentBox(s, pres, { x: dx, y: top, w: dw, h: 1.4, title: "Risk Arbiter", types: ["R"],
    line: { color: RED, width: 1.75 },
    body: [{ text: "Rules, not an LLM", options: { bold: true, color: RED2, breakLine: true } },
      { text: "Risk %, verdict and allowed actions. Veto over every agent." }] });
  agentBox(s, pres, { x: dx, y: bot - 1.4, w: dw, h: 1.4, title: "Call Guardian", types: ["R", "L"],
    body: "Supervisor: next best action and a one-line hint. The LLM may only pick from the allowed list." });

  colHead(s, "ACT · HAND OVER", ex, ew);
  agentBox(s, pres, { x: ex, y: top, w: ew, h: 1.4, title: "Scribe", types: ["R", "L"],
    body: "Handoff card + trust token: a verified caller is not re-verified. Fraud referral." });
  agentBox(s, pres, { x: ex, y: bot - 1.4, w: ew, h: 1.4, title: "Care agent", types: ["P"],
    body: "Asks the suggested check. Approves holds, owner push, fraud transfer." });

  // flow
  arrow(s, pres, cx + cw, mid, gx, mid);
  arrow(s, pres, gx + gw, mid, px, mid);
  arrow(s, pres, px + pw, top + 0.7, dx, top + 0.7);
  arrow(s, pres, dx + dw / 2, top + 1.4, dx + dw / 2, bot - 1.4);
  arrow(s, pres, dx + dw, bot - 0.7, ex, bot - 0.7);
  arrow(s, pres, ex + ew / 2, bot - 1.4, ex + ew / 2, top + 1.4);

  // learning loop strip
  const ly = 5.48, lh = 0.78;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: ly, w: R - M, h: lh, rectRadius: 0.12,
    fill: { color: RED, transparency: 88 }, line: { color: RED, width: 1 }, objectName: "learning-loop" });
  txt(s, [{ text: "LEARNING LOOP", options: { bold: true, color: RED2, breakLine: true } },
    { text: "after every call", options: { color: SOFT } }],
  { x: M + 0.2, y: ly + 0.14, w: 1.6, h: 0.5, fontSize: 11, charSpacing: 1 });
  const steps = [["1 Outcome Collector", "real outcomes"], ["2 Calibrator", "false alarms in budget"],
    ["3 Red Team", "new generators' fakes"], ["4 Model Steward", "champion vs challenger"]];
  const sx0 = 2.55, sw = 1.85, sg = 0.32;
  steps.forEach(([n, d], i) => {
    const x = sx0 + i * (sw + sg);
    txt(s, [{ text: n, options: { bold: true, color: WHITE, fontSize: 12, breakLine: true } },
      { text: d, options: { color: SOFT, fontSize: 11 } }], { x, y: ly + 0.13, w: sw, h: 0.52 });
    if (i < steps.length - 1) arrow(s, pres, x + sw - 0.02, ly + lh / 2, x + sw + sg - 0.06, ly + lh / 2, { color: RED2, width: 1.5 });
  });
  txt(s, [{ text: "Signed off", options: { bold: true, color: WHITE, breakLine: true } },
    { text: "by model risk", options: { color: SOFT } }],
  { x: sx0 + 4 * (sw + sg) - 0.05, y: ly + 0.13, w: R - (sx0 + 4 * (sw + sg)) - 0.1, h: 0.52, fontSize: 11 });
  arrow(s, pres, sx0 + 4 * (sw + sg) - sg - 0.08, ly + lh / 2, sx0 + 4 * (sw + sg) - 0.1, ly + lh / 2, { color: RED2, width: 1.5 });
  // outcomes flow down into the loop; better thresholds and models flow back up to the agents
  arrow(s, pres, ex + ew / 2, bot, ex + ew / 2, ly, { color: RED2, width: 1.5, dash: "dash" });
  arrow(s, pres, gx + gw / 2, ly, gx + gw / 2, bot, { color: RED2, width: 1.5, dash: "dash" });
  arrow(s, pres, px + pw / 2, ly, px + pw / 2, 5.26, { color: RED2, width: 1.5, dash: "dash" });

  txt(s, [{ text: "Models measure. Rules decide. Agents coordinate and explain. " },
    { text: "People approve.", options: { color: RED2 } }],
  { x: M, y: 6.42, w: R - M, h: 0.42, fontSize: 18, bold: true, color: WHITE, align: "center", valign: "middle" });
  txt(s, "Built: LangGraph + LangChain tools, traced in LangSmith · Runs on Google Cloud GKE with NVIDIA Riva, " +
    "Triton and NIM (Tech Coach approval pending)",
  { x: M, y: 6.96, w: R - M, h: 0.26, fontSize: 11, color: GRAY, align: "center" });

  s.addNotes([
    "TALK TRACK (about 2 minutes)",
    "The game showed it: different clones beat different defences. The app clone fooled our deepfake detector, the voiceprint caught it; " +
    "the clone in the call fooled the voiceprint, the detector caught it. So Shield is not one model, it is a team of specialist agents " +
    "around every call.",
    "Left to right. While the call is still in the IVR, the Gatekeeper scores the calling line and the account and flags a high-risk " +
    "request like a SIM change: that sets the starting risk and the queue. Once the caller speaks, four specialists work on every turn in " +
    "parallel: Voice Forensics runs two measured models (NVIDIA TitaNet voiceprint, Spectra-AASIST deepfake detector); the Conversation " +
    "Analyst reads timing, scripts and pressure, and spots an AI that says what it is; the Verifier scores the checks (a liveness phrase, " +
    "an account-history question, the owner's 'Not me' tap); the Concierge gives a customer's AI assistant a supervised front door.",
    "The Risk Arbiter is deliberately rules, not an LLM: the same evidence always gives the same risk, verdict and allowed actions, with " +
    "reasons. That is what makes it auditable. The Call Guardian picks the next best action within what the Arbiter allows; the care agent " +
    "approves anything that affects the customer; the Scribe hands over a card and a trust token so a verified caller is not re-verified on " +
    "transfer: the 60-90 seconds in the brief.",
    "After every call the learning loop labels outcomes, re-tunes thresholds inside a false-alarm budget, red-teams new voice generators and " +
    "promotes better models only with evidence and a sign-off. The LLM is optional everywhere: Shield runs fully on rules and models.",
    "",
    "LIKELY CHALLENGES",
    "- 'Is this really agentic, or a pipeline?' Agency is where it adds value: choosing the next check per caller, acting across channels " +
    "(owner push, consent, holds) with approval, and learning weekly. Scoring stays deterministic on purpose.",
    "- 'Could an LLM wrongly flag a customer?' No. The LLM never sets the risk; its suggestions must be on the Arbiter's allowed list, its " +
    "cues must quote the transcript, its summary must state the same risk. Otherwise the rules answer is used.",
    "- 'What if Shield is down?' Fail-safe: it listens to a forked copy of the audio, never sits in the call path; the agent falls back to " +
    "today's standard verification.",
    "- 'Latency?' Models and rules are in the per-turn path (target: risk on screen within 1 s of the caller stopping); LLM work is " +
    "asynchronous and never blocks a decision.",
    "- 'Is it built?' Yes: a LangGraph prototype with LangChain tools that reproduces the 7 verified use cases turn for turn, traced in " +
    "LangSmith, with a human-approval interrupt. Telephony, CTI and the owner push are simulated.",
    "- 'Approved tools?' NVIDIA Riva/Triton/NIM, the Hugging Face models and any LLM still need Tech Coach approval; LangChain is " +
    "provider-neutral, so the approved LLM drops in.",
    "- 'Privacy?' Voiceprints only with consent, encrypted with customer-managed keys inside a VPC Service Controls perimeter; transcripts " +
    "redacted before any LLM or trace.",
  ].join("\n"));
  return s;
}

// ---- slide 2: why it holds up --------------------------------------------------------------------------------
const EVIDENCE = [   // strongest consequence per agent; marker colour comes from ablation.json
  ["voice_forensics", "Voice Forensics", "Bill negotiator missed; no genuine caller can be verified"],
  ["conversation_analyst", "Conversation Analyst", "Customer's AI assistant sent to Fraud"],
  ["verifier", "Verifier", "Genuine customer held; two frauds not escalated"],
  ["supervisor", "Call Guardian", "Genuine customer held; negotiator not escalated"],
  ["gatekeeper", "Gatekeeper", "SIM change approved without the required liveness check"],
  ["concierge", "Concierge", "AI assistant can never get the customer's consent"],
  ["scribe", "Scribe", "No handoff card: each transfer repeats verification (60-90 s)"],
];

function slide2(pres) {
  const s = pres.addSlide();
  s.background = { color: INK };
  kicker(s, "WHY IT HOLDS UP");
  txt(s, [{ text: "Every agent earns its place,", options: { breakLine: true } },
    { text: "and Shield gets better every week", options: { color: RED2 } }],
  { x: M, y: 0.74, w: R - M, h: 1.04, fontSize: 30, bold: true, color: WHITE });

  // (a) evidence
  const ax = M, ay = 1.95, aw = 4.9, ah = 4.29;
  card(s, pres, ax, ay, aw, ah, "evidence");
  txt(s, "Switch one agent off: the verified calls break", { x: ax + 0.22, y: ay + 0.16, w: aw - 0.4, h: 0.3,
    fontSize: 14, bold: true, color: WHITE });
  txt(s, [{ text: "7 verified calls replayed without each agent; a check counts only if Shield asked for it.  " },
    { text: "● ", options: { color: RED2 } }, { text: "wrong outcome  " },
    { text: "● ", options: { color: AMBER } }, { text: "degraded" }],
  { x: ax + 0.22, y: ay + 0.5, w: aw - 0.4, h: 0.4, fontSize: 11, color: GRAY });
  EVIDENCE.forEach(([key, name, what], i) => {
    const sm = ablation.summary[key];
    const col = sm.wrong > 0 ? RED2 : sm.degraded > 0 ? AMBER : GRAY;
    const y = ay + 1.02 + i * 0.465;
    s.addShape(pres.shapes.OVAL, { x: ax + 0.24, y: y + 0.07, w: 0.15, h: 0.15, fill: { color: col },
      line: { type: "none" }, objectName: `marker-${key}` });
    txt(s, name, { x: ax + 0.5, y, w: 1.85, h: 0.3, fontSize: 12, bold: true, color: WHITE });
    txt(s, what, { x: ax + 2.38, y, w: aw - 2.55, h: 0.4, fontSize: 11, color: SOFT });
  });

  // (b) learning loop + safety
  const bx = ax + aw + 0.3, by = ay, bw = R - bx, bh = 2.74;
  card(s, pres, bx, by, bw, bh, "learning-and-safety");
  txt(s, "Learns every week, with evidence", { x: bx + 0.22, y: by + 0.16, w: bw - 0.4, h: 0.3, fontSize: 14,
    bold: true, color: WHITE });
  const steps = [["Outcome Collector", "real outcomes"], ["Calibrator", "false alarms in budget"],
    ["Red Team", "new generators' fakes"], ["Model Steward", "champion vs challenger"]];
  const stw = 1.42, stg = (bw - 0.44 - 4 * stw) / 3;
  steps.forEach(([n, d], i) => {
    const x = bx + 0.22 + i * (stw + stg), y = by + 0.54;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: stw, h: 0.76, rectRadius: 0.08,
      fill: { color: RED, transparency: 85 }, line: { color: RED, width: 1 }, objectName: `loop-${i}` });
    txt(s, [{ text: n, options: { bold: true, color: WHITE, fontSize: 11.5, breakLine: true } },
      { text: d, options: { color: SOFT, fontSize: 11 } }], { x: x + 0.08, y: y + 0.07, w: stw - 0.12, h: 0.64 });
    if (i < 3) arrow(s, pres, x + stw + 0.02, y + 0.38, x + stw + stg - 0.02, y + 0.38, { color: RED2, width: 1.5 });
  });
  txt(s, [{ text: "Promote only if ", options: { color: SOFT } },
    { text: "more fakes are caught at the same false-alarm rate", options: { color: WHITE, bold: true } },
    { text: " on held-out data, the 7 use cases still pass and model risk signs off. First challenger: Jegan's " +
      "two-model ensemble, running in shadow.", options: { color: SOFT } }],
  { x: bx + 0.22, y: by + 1.4, w: bw - 0.44, h: 0.56, fontSize: 11 });
  const ladder = [["Shadow", false], ["Advise", true], ["Act with approval", false], ["Act within guardrails", false]];
  const lw = [0.95, 1.0, 1.6, 1.85];
  let lx = bx + 0.22;
  ladder.forEach(([t, now], i) => {
    s.addText(now ? `${t} · today` : t, { shape: pres.shapes.ROUNDED_RECTANGLE, x: lx, y: by + 2.02, w: lw[i] + (now ? 0.45 : 0),
      h: 0.3, rectRadius: 0.15, fill: { color: now ? WHITE : CARD }, line: { color: "5A5955", width: 1 },
      color: now ? INK : SOFT, fontSize: 11, bold: now, align: "center", valign: "middle", margin: 0, fontFace: "Arial" });
    lx += lw[i] + (now ? 0.45 : 0) + 0.12;
  });
  txt(s, [{ text: "Never: ", options: { bold: true, color: RED2 } },
    { text: "hang up, refuse service, change an account, apply a credit", options: { color: SOFT } }],
  { x: bx + 0.22, y: by + 2.4, w: bw - 0.44, h: 0.26, fontSize: 11 });

  // (c) business case under stress
  const cy = by + bh + 0.18, ch = ay + ah - cy;
  card(s, pres, bx, cy, bw, ch, "business");
  const stats = [[BIZ.savings, "", "a year from transfers (the brief)"],
    [BIZ.paybackFull, " days", "payback at full production scale"],
    [BIZ.paybackHalf, " weeks", "payback if only half arrive verified"],
    [BIZ.stress, " months", "worst case: 30% verified, 2× run cost"]];
  const stw2 = (bw - 0.44) / 4;
  stats.forEach(([big, unit, label], i) => {
    const x = bx + 0.22 + i * stw2;
    txt(s, [{ text: big, options: { fontSize: 26, bold: true, color: i === 0 ? RED2 : WHITE } },
      { text: unit, options: { fontSize: 14, bold: true, color: WHITE } }], { x, y: cy + 0.08, w: stw2 - 0.1, h: 0.48,
      valign: "bottom" });
    txt(s, label, { x, y: cy + 0.58, w: stw2 - 0.15, h: 0.38, fontSize: 11, color: SOFT });
  });
  txt(s, `Build ${BIZ.build} incl. ${BIZ.agentic} for the agentic layer · full-scale run ≈ ${BIZ.runFull} a year`,
    { x: bx + 0.22, y: cy + ch - 0.32, w: bw - 0.44, h: 0.24, fontSize: 11, color: GRAY });

  // the ask
  const qy = 6.42;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: qy, w: R - M, h: 0.56, rectRadius: 0.12,
    fill: { color: RED, transparency: 88 }, line: { color: RED, width: 1.25 }, objectName: "the-ask" });
  s.addText("THE ASK", { shape: pres.shapes.ROUNDED_RECTANGLE, x: M + 0.14, y: qy + 0.12, w: 1.15, h: 0.32,
    rectRadius: 0.16, fill: { color: RED }, color: WHITE, fontSize: 11, bold: true, align: "center", valign: "middle",
    margin: 0, charSpacing: 1, fontFace: "Arial" });
  txt(s, [{ text: "A shadow-mode pilot on one high-risk queue (SIM change, port-out), measured against the Looker " +
      "chip_cs Handoffs baseline. ", options: { bold: true, color: WHITE } },
    { text: "Approvals: Tech Coach tools, biometric consent, model risk.", options: { color: SOFT } }],
  { x: M + 1.45, y: qy + 0.06, w: R - M - 1.6, h: 0.44, fontSize: 12, valign: "middle" });
  txt(s, "Evidence: agentic/reports/ablation.json (rules only, no LLM). Business inputs are assumptions in " +
    "shield_agents/business.py, to be replaced with Looker data.",
  { x: M, y: 7.08, w: R - M, h: 0.26, fontSize: 11, color: GRAY });

  s.addNotes([
    "TALK TRACK (about 2 minutes)",
    "Three things a sceptic should ask. First: does every agent earn its place? We replayed the 7 verified calls with each agent " +
    "switched off. A check only counts if Shield itself asked for it, and no answers are invented. Every agent's absence breaks " +
    "something: without Voice Forensics the human bill negotiator gets through and no genuine caller can ever be verified; without the " +
    "Conversation Analyst a customer's own AI assistant is sent to Fraud; without the Verifier or the Call Guardian a genuine customer " +
    "with a new SIM is held and fraud is not escalated; without the Gatekeeper a SIM change goes through without the liveness check the " +
    "policy requires; without the Concierge an assistant can never get consent; without the Scribe every transfer re-verifies.",
    "Second: will it keep up with better clones? The learning loop labels outcomes, keeps false alarms within budget, red-teams every " +
    "new voice generator and promotes a model only when it catches more fakes at the same false-alarm rate on held-out data, the 7 use " +
    "cases still pass and model risk signs off. Jegan's ensemble is the first challenger: in our check it caught 18 of 32 modern fakes " +
    "versus 1 of 32 today at zero false alarms, but on a small in-sample set, so it runs in shadow first. Autonomy grows the same way: " +
    "shadow, advise (today), act with approval, act within guardrails. Never: hang up, refuse service or change an account.",
    "Third: does the money hold? $2.28M a year from transfers (the brief's 76,000 hours). Build $87.75k including $32.75k for the " +
    "agentic layer. Even at full production run cost (about $236k a year with GPUs for speech and models) payback is about 16 days; " +
    "if only half of transfers arrive verified, about 5 weeks; harshest case (30% verified, double the run cost) under 6 months.",
    "The ask: a shadow-mode pilot on one high-risk queue, measured against the Looker chip_cs Handoffs baseline, and the approvals.",
    "",
    "LIKELY CHALLENGES",
    "- 'How good is the detector really?' Measured on small read-speech sets through a simulated G.711 line, known generators, scripted " +
    "call timing and simulated CTI: all held-out fakes caught, 0 of 120 real voices flagged. Against modern commercial voices today's " +
    "detector caught only 1 of 32: that is exactly why the checks are layered and why the learning loop exists.",
    "- 'Why is the Risk Arbiter not an agent?' On purpose: a decision that can hold a customer's account must be reproducible and " +
    "explainable for audit and model risk. Same evidence, same answer.",
    "- 'Isn't the ablation circular?' It uses the real engine and only removes one agent's evidence or actions; checks Shield would not " +
    "have asked are dropped, never simulated. It is 7 scripted calls: evidence of design, not production accuracy.",
    "- 'The submitted case said $2,000 a year to run.' That was model hosting only. Production with streaming speech recognition is " +
    "more (about $36k at pilot scale, $236k at full scale) and the payback still lands in weeks. If the contact-centre platform already " +
    "transcribes, the biggest GPU line drops.",
    "- '100% of transfers verified is optimistic.' Agreed: the value depends on consented voiceprint enrolment. At 50% it is $1.14M a " +
    "year and still pays back in about 5 weeks.",
    "- 'Fraud savings?' Not counted above. The fraud what-if in the business case uses mock inputs until the fraud team's data replaces them.",
    "- 'What does the pilot prove?' False-alarm rate on real calls in shadow, share of transfers that arrive verified, and handling " +
    "time after transfer versus the Looker baseline, before any agent sees a hint.",
  ].join("\n"));
  return s;
}

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";                      // 13.333 x 7.5 in
pres.title = "Deepfake Voice Shield: the agentic architecture";
pres.author = "Rajkumar, Pavithra, Pooja, Jegan";
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
if (!ONLY || ONLY === 1) slide1(pres);
if (!ONLY || ONLY === 2) slide2(pres);
pres.writeFile({ fileName: OUT }).then((f) => {
  // pptxgenjs writes folder entries into the zip; cloud viewers (Drive, OneDrive) can fail on them
  try { require("child_process").execFileSync("zip", ["-dq", f, "*/"]); } catch (e) { /* none present */ }
  console.log("wrote", f);
});
