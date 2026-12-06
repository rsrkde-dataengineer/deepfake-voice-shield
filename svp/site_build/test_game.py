"""End-to-end test of the SVP site's Game, Evidence (every voice), Test your ears and Real or clone? pages, through the
real Code.gs.

1. run_codegs.js runs web_app/Code.gs in Node over the local site folder (doGet for ?page=game/ears/same, getAudio for
   every clip, checkSetup), exactly the code Apps Script runs.
2. Chrome loads what doGet served, with google.script.run.getAudio answered from Code.gs's own getAudio output, and plays
   every round of the Game, checks each reveal (maker badge, both detectors, voiceprint), the scores and the audio.

    python test_game.py <site folder> <Code.gs> <screenshots dir> [expected voices]
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE, CODE, SHOTS = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
SHOTS.mkdir(parents=True, exist_ok=True)
EXPECTED_VOICES = int(sys.argv[4]) if len(sys.argv) > 4 else 74     # the audio files in Voice samples 2
MOCK = """
window.__pushed = []; window.__asked = [];
window.google = { script: {
  get run() { var s, f; var r = { withSuccessHandler: function (fn) { s = fn; return r; },
    withFailureHandler: function (fn) { f = fn; return r; },
    getAudio: function (n) { window.__asked.push(n); setTimeout(function () {
      var v = window.__B64[n]; v && v.indexOf('ERROR') !== 0 ? s(v) : f(new Error(v || 'missing')); }, 30); } };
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
print(subprocess.run(["node", str(Path(__file__).with_name("run_codegs.js")), str(CODE), str(SITE), str(out), "game", "ears", "same", "about",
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
                                                         f"(expected {EXPECTED_VOICES}, the files in Voice samples 2)")
    missing = [r["file"] for r in rows if served["audio"].get(r["file"], "ERROR").startswith("ERROR")]
    check(not missing, f"Code.gs serves the clip of every voice ({len(rows) - len(missing)} of {len(rows)}; missing "
                       f"{missing[:3]})")
    for k in pg.locator("#lib-run .kpi").all():
        print("      ", " | ".join(k.inner_text().split("\n")))
    before = len(pg.evaluate("window.__asked"))
    for f in [rows[0]["file"], next(r["file"] for r in rows if r["file"].startswith("v2_")), rows[-1]["file"]]:
        pg.click(f'[data-vplay="{f}"]'); pg.wait_for_timeout(600)
        fetched, btn = f in pg.evaluate("window.__asked"), pg.locator(f'[data-vplay="{f}"]')
        failed, state = "err" in (btn.get_attribute("class") or ""), "playing" if "pause" in btn.inner_html() else "loaded"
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
    b.close()

check(not errors, f"no page errors {errors[:3]}")
print(f"\n{len(fails)} failures" if fails else "\nALL CHECKS PASSED")
sys.exit(1 if fails else 0)
