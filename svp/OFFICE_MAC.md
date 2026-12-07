# Office Mac: run the SVP site as an Apps Script web app

What travels through git:

| What | Where | Notes |
|---|---|---|
| Code (site builder, tests, Apps Script) | branch `agentic-shield` | public repo, no voices |
| The site + every voice clip, slides, results | `svp/SVP_package.zip.enc` | encrypted; the team passphrase is shared privately and is never stored in git |

The site has 7 pages. The Live Demo now has a **Voice samples (103)** tab: every voice we collected replays like a call
(words as they are spoken, Shield's score every 2 seconds, the decision), with 4 **Demo picks** at the top.

## 1. Get the package (Terminal)

The package and `unpack.sh` are only on the branch **`agentic-shield`**, not on `main` (the repo's default branch). A plain
clone, a GitHub "Download ZIP" or a `git pull` on `main` doesn't have them: that gives "no such file or directory".

```bash
# no clone on this Mac yet:
git clone -b agentic-shield https://github.com/rsrkde-dataengineer/deepfake-voice-shield.git ~/deepfake-voice-shield
cd ~/deepfake-voice-shield

# or, in an existing clone (run from its top folder, the one with README.md and svp/):
git fetch origin && git checkout agentic-shield && git pull origin agentic-shield

git branch --show-current                   # must say: agentic-shield
ls -lh svp/unpack.sh svp/SVP_package.zip.enc   # the package is about 23 MB
zsh svp/unpack.sh                           # type the team passphrase
ls ~/Desktop/SVP_package/site/"Deepfake Voice Shield SVP" | wc -l    # 226 = index.html + 225 audio files
```

If `git checkout` refuses because of local changes, run `git stash` first.

`unpack.sh` writes `~/Desktop/SVP_package`: `site/Deepfake Voice Shield SVP` (the folder for Drive), `site/Code.gs`,
the opening slides, `for_slides`, and the voice results.

## 2. Google Drive (work account)

1. Open drive.google.com. If **My Drive** already has a folder **Deepfake Voice Shield SVP**, move it to the Trash (the
   script ignores the Trash). Leave the folder **Deepfake Voice Shield web** alone: that is the sprint submission.
2. Settings (gear) → **Convert uploads** must be off.
3. **New → Folder upload** → choose `~/Desktop/SVP_package/site/Deepfake Voice Shield SVP`. Wait until the upload
   panel says all 226 items are done. Don't rename the folder or the files.

**Only the page changed?** (the audio is the same, for example the 7 Dec 17:06 fix that starts every voice with sound):
unpack as in step 1, open the Drive folder **Deepfake Voice Shield SVP**, drag in just
`~/Desktop/SVP_package/site/Deepfake Voice Shield SVP/index.html`, and if Drive asks, choose **Replace existing file**
(keeping both is fine too: the script uses the newest copy). Then run `checkSetup` and check the version.

## 3. Apps Script

**If the SVP web app is already deployed** (you have its `/exec` link): Code.gs has not changed, so there is nothing to
paste and nothing to redeploy. Open the project at script.google.com, choose **checkSetup**, click **Run**, then open
**Execution log**. Expect:

```
Site served: version 2026-12-07 17:06
...
225 audio files. Setup OK: deploy it as a web app.
```

Reload the `/exec` link and you have the new site.

**First time on this account:**

1. script.google.com → **New project**. Rename it "Deepfake Voice Shield SVP".
2. Replace everything in `Code.gs` with `~/Desktop/SVP_package/site/Code.gs` (same as `svp/web_app/Code.gs`). Save.
3. Choose **checkSetup** → **Run** → allow access (your own Drive, read only). Check the log as above.
4. **Deploy → New deployment** → gear → **Web app**. Execute as: **Me**. Who has access: **Anyone within your
   organization**. **Deploy**, then copy the `/exec` link.

## 4. Open it

| Link | Opens |
|---|---|
| `<exec link>?page=demo` | Live Demo: click **Voice samples (103)**, the Demo picks are on top |
| `<exec link>?page=same` | Real or clone? (the opening game) |
| `<exec link>?page=game` | The 6-round Game |
| `<exec link>?page=evidence` | Every voice with its scores, and the held-out evaluation |
| `<exec link>?page=about` / `?page=value` | Shield in numbers / the business case |

In the Live Demo: **Play** (or Space) plays the voice, **↺** restarts, **Jump to the result** shows the decision and the
truth, ← → move between voices. The first play of a voice takes a second or two while Apps Script sends the audio.

## 5. The demo picks (what to say)

| Pick | What the audience sees | Say |
|---|---|---|
| Real human 3 | green, **Proceed** | "A real teammate. Her voice matches her voiceprint, so Shield verifies her: no extra questions, no re-verification after a transfer." |
| ElevenLabs voice clone 1 | red from 4 s, **Escalate** | "A clone of one of our own teammates, made with ElevenLabs from a short sample. Flagged after 4 seconds of speech." |
| Qwen3-TTS 27 | red from 4 s, **Escalate** | "The threat in the brief: an AI customer negotiating a bill. Flagged before it has asked for anything." |
| Voice-cloning app 2 | amber, **Verify** | "This clone fools today's deepfake detector. It still doesn't get through: the voiceprint says it isn't her, so the agent sends a push to her phone first." |

If someone asks how good it is overall: on the phone line, today's detector catches **80 of 98** AI voices we collected
and flags **0 of 4** real ones; the upgraded detector in testing catches 98 of 98 but wrongly flags 1 of the 4 real
voices. The Evidence page lists every voice, misses included. Small sets made by our team, not production accuracy.

## 6. Check before the meeting (2 minutes)

- Sound on. Play each Demo pick once: the words appear, the chart builds, the card changes at 4 s.
- `?page=evidence`: the first table says 103 voices.
- Keep a second tab open on `?page=demo` in case the network is slow.

**Backup without network or Apps Script:** double-click `~/Desktop/SVP_package/site/Deepfake Voice Shield SVP/index.html`
and add `#demo` to the address. It runs offline, audio included.

## If something is off

| You see | Do |
|---|---|
| `checkSetup` says an old version | An older copy of the folder is still the newest one: trash it and run `checkSetup` again |
| "Drive folder ... not found" | The folder must be in My Drive of the account that owns the script, named exactly `Deepfake Voice Shield SVP` |
| "... is missing from the Drive folder" | The upload isn't finished, or a file was converted: upload the folder again with Convert uploads off |
| `no such file or directory: svp/unpack.sh` (or the `.enc` file) | You're on `main`, or inside `svp/` already (the prompt ends in `svp %`): there, run `zsh unpack.sh`; or `cd ..` first. `git branch --show-current` must say `agentic-shield` |
| `fopen('/SVP_package.zip.enc')` ... No such file | An older `unpack.sh` run with `sh`: `git pull origin agentic-shield` (fixed), or run it with `zsh` |
| `unpack.sh`: `bad decrypt` | Wrong passphrase (type it again), or an old package: `git pull origin agentic-shield` |
| `unpack.sh`: `unknown option -pbkdf2` | Old macOS OpenSSL: `brew install openssl@3`, then in `svp/unpack.sh` change `/usr/bin/openssl` to `$(brew --prefix openssl@3)/bin/openssl` |
| A voice doesn't play | Wait a few seconds and press Play again; if it still fails, check that its `lv_*.m4a` file is in the Drive folder |
