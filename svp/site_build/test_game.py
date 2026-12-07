"""End-to-end test of the SVP site's Game, Evidence (every voice), Test your ears and Real or clone? pages, through the
real Code.gs.

1. run_codegs.js runs web_app/Code.gs in Node over the local site folder (doGet for ?page=game/ears/same, getAudio for
   every clip, checkSetup), exactly the code Apps Script runs.
2. Chrome loads what doGet served, with google.script.run.getAudio answered from Code.gs's own getAudio output, and plays
   every round of the Game, checks each reveal (maker badge, both detectors, voiceprint), the scores and the audio.

    python test_game.py <site folder> <Code.gs> <screenshots dir> [expected voices]
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE, CODE, SHOTS = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
SHOTS.mkdir(parents=True, exist_ok=True)
EXPECTED_VOICES = int(sys.argv[4]) if len(sys.argv) > 4 else 103    # the audio files in Voice samples 3
MOCK = """
window.__pushed = []; window.__asked = []; window.__media = [];
(function () { var p = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () { window.__media.push(this); return p.apply(this, arguments); }; })();
window.google = { script: {
  get run() { var s, f; var r = { withSuccessHandler: function (fn) { s = fn; return r; },
    withFailureHandler: function (fn) { f = fn; return r; },
    getAudio: function (n) { window.__asked.push(n); setTimeout(function () {
      var v = window.__B64[n]; v && v.indexOf('ERROR') !== 0 ? s(v) : f(new Error(v || 'missing')); }, window.__delay || 30); } };
    return r; },
  history: { push: function (st, p) { window.__pushed.push(p.page); }, setChangeHandler: function (fn) { window.__change = fn; } },
  url: { getLocation: function (cb) { cb({ parameter: {}, hash: '' }); } } } };
"""
fails = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


out = Path(tempfile.mkdtemp()) / "served.json"
print(subprocess.run(["node", str(Path(__file__).with_name("run_codegs.js")), str(CODE), str(SITE), str(out), "game", "ears", "same", "about", "demo",
                      "evidence"],
                     check=True, capture_output=True, text=True).stdout.strip())
served = json.loads(out.read_text())
check(all(not v.startswith("ERROR") for v in served["audio"].values()), f"Code.gs getAudio serves all {len(served['audio'])} clips")
check(len(served["rejected"]) == 4, "Code.gs getAudio rejects names outside the allow-list")
check(any("Setup OK" in line for line in served["setupLog"]), "Code.gs checkSetup reports Setup OK")

errors = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    ctx = b.new_context(viewport={"width": 1300, "height": 900})
    ctx.add_init_script("window.__B64 = " + json.dumps(served["audio"]) + ";" + MOCK)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page_file = Path(tempfile.mkdtemp()) / "game.html"
    page_file.write_text(served["pages"]["game"])
    pg.goto(page_file.as_uri()); pg.wait_for_timeout(700)
    vis = pg.evaluate("[...document.querySelectorAll('.page')].filter(p => !p.hidden).map(p => p.id).join()")
    check(vis == "page-game", f"?page=game opens the Game (visible: {vis})")
    lib = pg.evaluate("DATA.library")
    rounds = pg.evaluate("document.querySelectorAll('#page-game h2').length && document.querySelector('#page-game h2').textContent")
    print("     ", rounds, "|", len(lib["rounds"]), "rounds,", len(lib["clips"]), "library clips")
    total = 0
    for r in range(len(lib["rounds"])):
        heading = pg.inner_text("#page-game h2")
        check(heading == f"Round {r + 1} of {len(lib['rounds'])}", f"round heading '{heading}'")
        n = pg.locator("#page-game .qcard").count()
        check(n == 4, f"round {r + 1}: {n} callers")
        pg.click("[data-kplay='0']"); pg.wait_for_timeout(1300)
        width = pg.evaluate("document.getElementById('kbar-0').style.width")
        check(width not in ("", "0", "0%"), f"round {r + 1}: caller A plays through Code.gs getAudio (progress {width})")
        pg.click("[data-kplay='0']")
        for i in range(n):
            pg.click(f"[data-ka='ai'][data-kq='{i}']")
            txt = pg.inner_text(f"#kr-{i}")
            first = txt.split("\n")[0]
            maker = txt.split("\n")[1] if "\n" in txt else ""
            has_today = "Shield today (Spectra-AASIST)" in txt
            has_ens = "In testing: Spectra-AASIST + AASIST3" in txt
            link = pg.locator(f"#kr-{i} [data-call]")
            target = link.get_attribute("data-call") if link.count() == 1 else None
            check(has_today and has_ens and ("made with" in txt.lower() or "real human" in txt.lower()) and target,
                  f"r{r + 1} {chr(65 + i)}: {first} | {maker[:44]} | link -> {target}")
            total += 1
        summary = pg.inner_text("#k-round")
        print("      ", summary.split("\n")[0])
        pg.screenshot(path=str(SHOTS / f"game_round{r + 1}.png"), full_page=True)
        if r < len(lib["rounds"]) - 1:
            pg.click("#k-next"); pg.wait_for_timeout(250)
    check("Final score" in pg.inner_text("#k-round"), "last round shows the final score")
    pg.click("#k-round #k-reset"); pg.wait_for_timeout(200)
    check(pg.inner_text("#page-game h2") == f"Round 1 of {len(lib['rounds'])}", "Play again goes back to round 1")
    asked = set(pg.evaluate("window.__asked"))
    print(f"      clips fetched through getAudio: {len(asked)}")
    check(all(served["audio"].get(n, "ERROR").find("ERROR") != 0 for n in asked), "every clip the Game asked for was served")

    # a Game link opens the live demo on that call (round 1, caller A: the ElevenLabs clone)
    pg.click("[data-ka='ai'][data-kq='0']")
    target = pg.locator("#kr-0 [data-call]").get_attribute("data-call")
    pg.click("#kr-0 [data-call]"); pg.wait_for_timeout(300)
    vis = pg.evaluate("[...document.querySelectorAll('.page')].filter(p => !p.hidden).map(p => p.id).join()")
    active = pg.inner_text("#calls .call-btn.active").splitlines()[0]
    check(vis == "page-demo", f"Game link -> {target} opens the live demo on '{active}'")

    # Home (About): Shield in numbers
    page_file.write_text(served["pages"]["about"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    tiles = pg.locator("#in-numbers .kpi")
    check(tiles.count() == 8, f"Home: 'Shield in numbers' shows {tiles.count()} figures")
    for k in range(tiles.count()):
        print("      ", " | ".join(tiles.nth(k).inner_text().split("\n")))
    pg.locator("#in-numbers").screenshot(path=str(SHOTS / "home_numbers.png"))

    # Evidence: the latest test run, every voice in Voice samples 2, each playable through Code.gs
    page_file.write_text(served["pages"]["evidence"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    rows = pg.evaluate("DATA.library.all.rows")
    voices = pg.locator("#lib-run table.voices tbody tr")
    check(voices.count() == len(rows) == EXPECTED_VOICES, f"Evidence: {voices.count()} voices listed "
                                                         f"(expected {EXPECTED_VOICES}, the files in Voice samples 3)")
    missing = [r["file"] for r in rows if served["audio"].get(r["file"], "ERROR").startswith("ERROR")]
    check(not missing, f"Code.gs serves the clip of every voice ({len(rows) - len(missing)} of {len(rows)}; missing "
                       f"{missing[:3]})")
    for k in pg.locator("#lib-run .kpi").all():
        print("      ", " | ".join(k.inner_text().split("\n")))
    before = len(pg.evaluate("window.__asked"))
    pause_icon = pg.evaluate("DATA.icons.pause")
    for f in [rows[0]["file"], next(r["file"] for r in rows if r["file"].startswith("v2_")), rows[-1]["file"]]:
        pg.click(f'[data-vplay="{f}"]'); pg.wait_for_timeout(600)
        fetched, btn = f in pg.evaluate("window.__asked"), pg.locator(f'[data-vplay="{f}"]')
        failed, state = "err" in (btn.get_attribute("class") or ""), "playing" if pause_icon in btn.inner_html() else "loaded"
        check(fetched and not failed, f"Evidence: plays {f} through Code.gs getAudio ({state})")
    check(len(pg.evaluate("window.__asked")) > before, "Evidence: the play buttons fetch audio")
    ai = [r for r in rows if r["truth"] == "ai"]
    real = [r for r in rows if r["truth"] == "real"]
    for sel, want, what in [('[data-lf="ai"]', len(ai), "AI voices"), ('[data-lf="real"]', len(real), "real voices"),
                            ('[data-lf="missed"]', sum(not r["phone"]["today"] for r in ai), "missed today (phone)")]:
        pg.click(sel); pg.wait_for_timeout(150)
        check(voices.count() == want, f"Evidence filter '{what}': {voices.count()} rows")
    pg.click('[data-lch="clean"]'); pg.wait_for_timeout(150)
    check(voices.count() == sum(not r["clean"]["today"] for r in ai), "Evidence: clean audio switches the scores")
    pg.click('tr[data-lmaker="ChatGPT voice"]'); pg.wait_for_timeout(150)
    check(voices.count() == sum(r["maker"] == "ChatGPT voice" for r in rows), f"Evidence: maker row filters "
                                                                              f"({voices.count()} ChatGPT voices)")
    pg.click('[data-lf="all"]'); pg.click('[data-lch="phone"]'); pg.wait_for_timeout(150)
    text = pg.inner_text("#lib-run")
    check(not any(n in text for n in ("Pavithra", "Pooja", "Jegan")), "Evidence: no teammate is named")
    pg.screenshot(path=str(SHOTS / "evidence.png"), full_page=True)
    k = next(i for i, r in enumerate(rows) if r["maker"] == "Grok voice")
    pg.click(f'[data-sample="{k}"]'); pg.wait_for_timeout(300)
    vis = pg.evaluate("[...document.querySelectorAll('.page')].filter(p => !p.hidden).map(p => p.id).join()")
    check(vis == "page-demo" and pg.inner_text("#s-meta").startswith("Grok voice 1"),
          f"Evidence 'Screen it in the Live Demo' opens that voice ({pg.inner_text('#s-meta')[:30]})")

    # Live Demo, Voice samples tab: every voice replayed like a call (svp/voice_timeline.py): the models every 2 s on the
    # audio heard so far, the phase-1 decision at each step (agentic/shield/policy.py), the words as they are spoken
    page_file.write_text(served["pages"]["demo"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    tabs = pg.locator("#call-groups [data-group]")
    check(tabs.count() == 3 and tabs.nth(2).inner_text() == f"Voice samples ({EXPECTED_VOICES})",
          f"Live Demo: 3 tabs ({' | '.join(t.inner_text() for t in tabs.all())})")
    pg.click('#call-groups [data-group="samples"]'); pg.wait_for_timeout(200)
    listed = set(pg.eval_on_selector_all("#calls [data-si]", "bs => bs.map(b => b.dataset.si)"))
    check(len(listed) == EXPECTED_VOICES and pg.is_visible("#sample-view") and not pg.is_visible("#call-view")
          and not pg.is_visible("#next") and pg.is_visible("#play"),
          f"Live Demo: Voice samples lists {len(listed)} voices; the replay view and its controls show")
    import importlib.util
    spec = importlib.util.spec_from_file_location("policy", Path(__file__).resolve().parents[2] / "agentic" / "shield" / "policy.py")
    policy = importlib.util.module_from_spec(spec); spec.loader.exec_module(policy)
    steps = [(r, s) for r in rows for s in r["live"]["steps"]]
    wrong = [r["file"] for r, s in steps if s["outcome"] != policy.decide(s["p"], s["sim"], seconds=s["t"])["outcome"]]
    check(not wrong, f"Live Demo: every step's decision is the phase-1 decision table's ({len(steps) - len(wrong)} of {len(steps)} steps)")
    check(not [r for r in rows if r["truth"] == "ai" and r["live"]["steps"][-1]["action"] == "PROCEED"],
          "Live Demo: no AI voice ends with PROCEED")
    check(all(r["live"]["steps"][0]["t"] >= 4 or r["live"]["seconds"] < 4 for r in rows), "Live Demo: Shield first scores at 4 s")
    names = re.compile(r"Pavithra|Pooja|Jegan|Rajkumar", re.I)
    check(not [r for r in rows if names.search(json.dumps(r["live"]["words"]) + json.dumps(r["live"]["segments"]))],
          "Live Demo: no teammate is named in any transcript")
    with_words = sum(bool(r["live"]["words"]) for r in rows)
    check(with_words >= len(rows) - 2, f"Live Demo: {with_words} of {len(rows)} voices have a transcript")
    pick_files = [p["file"] for p in pg.evaluate("DATA.library.all.picks")]
    picks = [next(i for i, r in enumerate(rows) if r["file"] == f) for f in pick_files]
    check(2 <= len(picks) <= 5, f"Live Demo: {len(picks)} demo picks listed first")
    label = {"ESCALATE": "Escalate to Fraud", "VERIFY": "Verify", "PROCEED": "Proceed", "CONSENT": "Consent first"}
    for i in picks:
        r, f = rows[i], rows[i]["live"]["steps"][-1]
        pg.click(f'#calls [data-si="{i}"] >> nth=0'); pg.wait_for_timeout(150)
        waiting = "Waiting for the caller" in pg.inner_text("#s-decision")
        pg.click("#end"); pg.wait_for_timeout(150)
        card, truth = pg.inner_text("#s-decision"), pg.inner_text("#s-truth")
        ok = waiting and label[f["action"]] in card and f["label"] in card and "Truth:" in truth
        check(ok and pg.is_visible("#s-pick"), f"Demo pick {i + 1}: {pg.inner_text('#s-meta')[:40]} -> {f['action']} "
                                               f"({f['label']}, {f['p']:.0%} synthetic)")
        pg.screenshot(path=str(SHOTS / f"demo_pick_{i + 1}.png"), full_page=True)
    # play one voice for real: audio through Code.gs, words appear, Shield scores from 4 s
    i = picks[0]
    pg.click(f'#calls [data-si="{i}"] >> nth=0'); pg.wait_for_timeout(150)
    pg.click("#play"); pg.wait_for_timeout(2500)
    early = pg.inner_text("#s-decision")
    pg.wait_for_timeout(3500)
    later, words = pg.inner_text("#s-decision"), pg.inner_text("#s-transcript")
    prog = pg.inner_text("#progress")
    t = int(prog.split(" of ")[0].split(":")[0]) * 60 + int(prog.split(" of ")[0].split(":")[1]) if " of " in prog else 0
    check(rows[i]["live"]["audio"] in pg.evaluate("window.__asked") and t > 4 and "Listening" in early
          and "Listening" not in later and len(words.split()) > 5,
          f"Live Demo replay: plays through getAudio, listening at 2.5 s, scored by 6 s (t={t:.1f}s), words: '{words.splitlines()[-1][:40]}'")
    pg.screenshot(path=str(SHOTS / "demo_replay_playing.png"), full_page=True)
    pg.click("#play")
    # Apps Script takes a second or more per audio file: Play pressed at once must wait and then play WITH sound
    pg.evaluate("window.__delay = 2000; window.__media.forEach(a => a.pause()); window.__media = []")
    j = next(k for k in range(len(rows)) if k not in picks and k != i + 1 and k > 20)
    pg.click(f'#calls [data-si="{j}"] >> nth=0'); pg.click("#play"); pg.wait_for_timeout(200)
    waiting = pg.inner_text("#play")
    pg.wait_for_timeout(4000)
    heard = pg.evaluate("window.__media.some(a => a.currentTime > 0.8 && !a.paused)")
    check(waiting == "Loading…" and heard, f"Live Demo, slow network: Play at once waits ('{waiting}') and plays with sound: {heard}")
    pg.click("#play"); pg.evaluate("window.__delay = 0")
    pg.click(f'#calls [data-si="{i}"] >> nth=0'); pg.wait_for_timeout(100)
    pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(100)
    check(pg.get_attribute("#calls .call-btn.active", "data-si") == str(i + 1), "Live Demo: the right arrow picks the next voice")
    text = pg.inner_text("#sample-view") + pg.inner_text("#calls")
    check(not names.search(text), "Live Demo voice samples: no teammate is named on screen")
    pg.click('#call-groups [data-group="cases"]'); pg.wait_for_timeout(200)
    check(pg.is_visible("#call-view") and not pg.is_visible("#sample-view") and pg.is_visible("#next")
          and pg.inner_text("#play") == "Play call", "Live Demo: back to Use cases shows the call replay")

    # Test your ears: unchanged (six callers, one round, no maker badge)
    page_file.write_text(served["pages"]["ears"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    check(pg.locator("#page-ears .qcard").count() == 6, "Test your ears: six callers")
    for i in range(6):
        pg.click(f"[data-qa='ai'][data-qq='{i}']")
    s = pg.inner_text("#q-score")
    check(s.startswith("You: 2 of 6 right") and "Made with" not in pg.inner_text("#page-ears"), f"Test your ears score: {s[:60]}")

    # Real or clone?: the name only in the title
    page_file.write_text(served["pages"]["same"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    pg.click(".gpick >> nth=0"); pg.click(".gpick >> nth=2"); pg.wait_for_timeout(200)
    check(pg.inner_text("#page-same").count("Pavithra") == 1, "Real or clone?: 'Pavithra' only in the title")

    # phone width
    pg.set_viewport_size({"width": 390, "height": 844})
    page_file.write_text(served["pages"]["game"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    pg.click("[data-ka='human'][data-kq='1']")
    over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check(over <= 0, f"Game at phone width: horizontal overflow {over}px")
    pg.screenshot(path=str(SHOTS / "game_phone.png"), full_page=True)
    page_file.write_text(served["pages"]["evidence"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check(over <= 0, f"Evidence at phone width: horizontal overflow {over}px")
    pg.screenshot(path=str(SHOTS / "evidence_phone.png"), full_page=False)
    page_file.write_text(served["pages"]["demo"]); pg.goto(page_file.as_uri()); pg.wait_for_timeout(500)
    pg.click('#call-groups [data-group="samples"]'); pg.wait_for_timeout(200)
    over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check(over <= 0, f"Live Demo voice samples at phone width: horizontal overflow {over}px")
    pg.screenshot(path=str(SHOTS / "demo_samples_phone.png"), full_page=True)
    b.close()

check(not errors, f"no page errors {errors[:3]}")
print(f"\n{len(fails)} failures" if fails else "\nALL CHECKS PASSED")
sys.exit(1 if fails else 0)
