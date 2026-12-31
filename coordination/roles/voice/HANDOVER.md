# Handover: Voice lead

Rewritten 29 December 2026, checked and corrected 30 December 2026. A new agent can continue from this file alone. Keep it true: update it after every run and every finished piece, before you end your turn (owner's wish, passed on by the coordinator).

## Where we stand
- **Test video 1 is finished (30 December) and its voice is measured:** technically clean, 13.12 characters a second, captions in time. Nobody has listened to it yet. All in `reports/2026-12-30_voice-of-video-1.md`. The main version and the state of the next video stand in `coordination\ROUND.md` (1 January: test video 2 is finished; test video 3 is made anew after Script's repair). **Voice waits: start nothing new until the coordinator writes.**
- **Test video 2, read from its word-time file (1 January):** 13.65 characters a second (906 in 66.39 s), no part spoken again; the listener worked in the real run: 99.2% heard, no place. English words in Urdu letters in it: اے آئی، ڈرائیونگ، ڈیٹا، روبوٹ. Nobody has judged the pronunciation.
- **The shared goal since 1 January: the video must hold the audience's attention (`RULES_FOR_LEADS.md`).** For Voice: a lively opening, a change of pace, short pauses, no word that makes a listener stumble. Measured in video 2: each sentence 13.1 to 14.2 characters a second (very even), pauses 0.12 to 0.78 s, longest sentence 37 words in 12.4 s. No clear fault; whether it sounds lively is not judged by anyone. Eleven v4 has no slider for speed or style, so the text (questions, full stops, short sentences) is the only means in use. Idea for after video 3, only if the owner finds the voice flat: the same opening spoken in two or three ways, paid, with a test sheet.
- **Text of the stopped video 3, read for the coordinator (1 January), nothing spoken:** doubts are "تھمب نیل" (can be read "neel"), "ان پانچ" (in or un: write اِن), "کلپس", "اسسٹنٹ"; "آنلائن" better "آن لائن"; the mark ؛ was never spoken by Amjid, a full stop is known to work. These are doubts from reading, not measured.
- Voice: "Amjid - Urdu Documentary Narrator", `vH5LP38dcYJ3CIbC2rKX`, on `eleven_v4`. The owner chose it and, as the coordinator reported, called it perfect. It is trained for the v4 models only.
- **The listener only names places to check by ear (coordinator's yes, 30 December).** It failed two fresh tests as a judge that orders new recordings (`reports/2026-12-30_listener-second-test.md`), so it never records again, never stops or changes a video and costs nothing. **Merged (131) and switched on, 30 December about 21:45.** If it is missing or fails, a video still runs, and the report says that no program listened.
- No paid voice test is planned or approved.

| Pull request | What | State |
|---|---|---|
| 55, 65 | six repairs; numbers spoken, parts of at most 40 s, one retake | merged |
| 80 | one speaking speed | merged |
| 89 | the listener, first version | merged, but it could never start (see below) |
| 97 | Amjid on `eleven_v4` in all three ElevenLabs profiles, price record | merged |
| 98 | Urdu planned at 13.5 characters a second | merged |
| 131 | the listener starts, listens faster, and gives the report at most five places to check by ear (commit `1d46b09`) | merged, in main `cc6e9bf` |

**How it works now:** `ElevenLabsVoice._listen` hears the finished recordings and catches every failure; `listen.compare` gives `places` (sure or less sure; words of about the same length are only spelled differently and left out); the word-time file keeps all under `listened.places`; `listen.for_report` puts at most five into `qc.voice`, shown on the approval 2 page by `gate_view.format_qc`. On the saved clips: a place in 1 of 11 good parts, in 55 of 56 clips with three or more wrong words (`ears_places.py <tools>`; the rule was made on these clips). Video 1: no place.

## Read in this order
1. `roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `DECISIONS.md` (decision 19: the owner's "run the test" in your own chat starts a paid test)
2. This file
3. `docs/VOICE.md` in the repository: how the voice step works
4. Only when needed: `plans/PLAN_voice.md`, `plans/RESEARCH_voice.md`

## Next, in this order
1. **The listener is on:** `E:\content-engine\models\listener\ready.json`. Every working copy on this PC finds it by itself; tests do not use it (`tests/conftest.py`). To switch it off, rename the file to `ready.on-hold.json`. A video of one minute takes about 2.5 minutes longer on a free PC, up to about 4 when it is slower. **Checked in `work\platform` on main `cc6e9bf`, 30 December (`ears_step.py`, 26 s of speech in two clips):** with the PC free (`--alone`, 23:35) it took 113 s, named the planted repeat near "والے" and nothing in the good clip. At 21:57, beside another lead's program, it gave up after 371 s and there was no list. So run a video whose list you want with `--alone`.
2. **No third test of the same limits now.** Nearly all recordings with a script are used. Every finished video brings a new one by Amjid; copy its sound and words into the test set (`ears/art_*.json`, `snd/art_*.wav`). The test itself: `ears_second.py <tools> list|hear|judge` (it checks the place of each fault).
3. **Done 30 December: video 1's voice was heard with the final settings.** No fault, one doubt: 41.7 to 42.5 s, "مطالعہ". Do the same for video 2 when it exists: `VP_VOICE_LISTENER=<tools>/listener bash <tools>/turn.sh E:/content-engine/work/voice/.venv/Scripts/python.exe -X utf8 <tools>/ears_video.py <run folder>`. Information for the owner, not a judgement on pronunciation.
4. **Look at the voice of the next video** as for video 1 (`tools/video_check`, below). 13.5 characters a second stays while the voice is between 12.9 and 14.3. Outside that range correct `urdu_chars_per_second` in `config/targets.yaml`, the default in `src/vp/profiles/targets.py`, `docs/TARGETS.md`, `AGENTS.md` and the tests that name 13.5.
5. **Settings in use:** `beam_size` 1 and up to 8 threads (8 are hardly faster than 4). Words said twice are found by too much sound for one word (`STRETCH_SURE_S`, `STRETCH_S` in `listen.py`), because Whisper writes them only once. A smaller model would be a new download and needs the owner's yes in your chat.
6. Plan step 4: own word times, also for a client recording without a word-time file (`src/vp/adapters/supplied_narration.py`). The two models are not downloaded: `kingabzpro/wav2vec2-large-xls-r-300m-Urdu` (1.3 GB) and `facebook/wav2vec2-base-960h` (0.4 GB), both Apache 2.0, huggingface.co. On 28 December the owner said yes to the listening models after a question that named all of them (about 5 GB).

## Who waits for whom
- Nothing of Voice is in the PC's line. No pull request of Voice is open.
- Owner: nothing is needed now. A paid test, for example Amjid's speed in English, needs "run the test" in your chat.

## Folders and commands
- Working copy: `E:\content-engine\work\voice`, still on the merged branch `fix/listener-measured`, clean, all branches pushed. Start new work on a new branch from `origin/main`. No `python` on the path: use `.venv\Scripts\python.exe`.
- Listening program and model: `E:\content-engine\models\listener` (Whisper large-v3, 3.1 GB, MIT, fingerprint checked; `av` is 16.0.1 on purpose).
- My scripts: `E:\content-engine\coordination\roles\voice\tools`. Amjid's trial: `E:\content-engine\runs\voice-trial-amjid\amjid.wav`.

**Waiting line (coordinator, 30 December):** every test program, render and measurement starts in the background through `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py voice -- <program and arguments>`; `--who` shows who runs. The listener needs `--alone` before the `--`; the coordinator allowed its measurement on 30 December.

**The whole measurement, in the background:** `bash E:/content-engine/coordination/roles/voice/tools/ears_queue.sh 2>&1 | tee -a E:/content-engine/coordination/roles/voice/tools/ears/measure.log`. It goes through the line in turns of about 13 minutes, lets the coordinator's test go first and stops at `ALL HEARD`. The single steps, if you need them:

Git Bash, in `work/voice`, on the branch `fix/listener-measured`:
```
T=E:/content-engine/coordination/roles/voice/tools
export VP_VOICE_LISTENER=$T/listener
.venv/Scripts/python.exe -X utf8 $T/ears_amjid.py $T    # Amjid's trial, twice
.venv/Scripts/python.exe -X utf8 $T/ears.py $T good     # 11 real parts, 299 s of sound
.venv/Scripts/python.exe -X utf8 $T/ears.py $T bad      # 27 clips with planted mistakes, 294 s
```
`tools/listener/ready.json` points to the installed model, so this also works while the listener is off for videos. What was heard is saved in `tools/ears/heard_good.jsonl` and `heard_bad.jsonl`, so limits can be tried again without listening again. Run them in the background, one after the other, never side by side. **Time: about 12 minutes for each set on a free PC.** Each clip is saved as soon as it is heard, and `ears.py` skips what is saved. **To hear everything again after a change of the listener, move `heard_good.jsonl`, `heard_bad.jsonl` and `amjid.txt` away first.**

Other scripts there: `trial.py` makes one recording through the real voice step (`dry` sends nothing; `PAY` costs money and needs a new approval record and a new `RUN` name), `el_free.py` reads the voice, the models and the plan at ElevenLabs without cost, `direct.sh` starts the listening program alone and shows its error, `pair.py` found the scripts of the old recordings, `meas.py` measures loudness and pauses.

`video_check/timing.py` and `sound.py` made the numbers for video 1. Run them with the listening program's Python (it has `numpy`): `<run folder> <temporary folder>`; the temporary folder needs `master.wav` and `vertical.wav`, the sound of the two videos at 24,000 samples a second (`ffmpeg -vn -i ... -ar 24000`). The file names of video 1 stand in the scripts and must be changed for another run.

Progress list, my tasks V1 to V9: `uv run --no-project python E:/content-engine/coordination/progress/progress.py show`.

## Measured
| What | Result |
|---|---|
| Amjid, 271 characters in 5 short sentences | 20.56 s, 13.2 characters a second |
| Expected for real scripts (longer sentences, fewer pauses) | 13.2 to 13.9, so 13.5 is planned |
| Test video 1, 761 characters in 8 sentences | 58.02 s, 13.12 characters a second; 155 of 155 word times right; pauses between sentences 0.20 to 0.49 s; -14.9 LUFS |
| Word times on `eleven_v4` | 62 of 62 words, in order, none without length |
| Cost of that trial | $0.09 booked; 110 credits, 0.4 a character, about $0.02 of the $6 plan (40,000 credits) |
| Listener on that trial | 97.6% of the letters, no fault, one small doubt |
| Time with the old settings (4 threads, `beam_size` 5), PC free | 3.4 to 3.5 times the length of the speech, short clips up to 5.4 times; loading about 20 s |
| Good parts (11, from three old recordings and video 1) | no false alarm. With so few parts up to about 1 in 4 is still possible |
| 4 words skipped | 7 of 7 found as a fault |
| 2 words skipped | 1 of 9 as a fault, the other 8 as a doubt with their place |
| 3 words said twice | first rules 0 of 11; new rule 8 of 11 as a fault, 3 as a doubt (**same clips on which the rule was made**) |
| **Fresh test, final settings (`c092bc1`), 30 December** | **not passed** |
| Time, final settings | 2.2 times the length of the speech on good parts, 2.9 on short clips |
| 11 good parts | no false alarm |
| 5 words said twice | 6 of 6 found |
| 3 words said twice | 3 of 7 found (mark: 5); 2 more got a fault that names the second word after them, which counts as a false alarm; 1 a doubt; 1 nothing |
| 3 words skipped | 5 of 6 found, the sixth a doubt |
| 2 words said twice | 0 of 7 as a fault, 4 as a doubt |
| **Second fresh test, same code, 30 December** | **not passed**: no false alarm; 5 words twice 6 of 6; 3 words twice 3 of 7 (4 doubts); 3 words skipped 3 of 6 (3 doubts); 2 words twice 4 of 7 as a doubt; 2.1 times the length |
| English | never measured: there is no English recording with its script |

## Tried and failed
- **Listener as merged in PR 89:** stopped at once. Our `src/vp/voice/numbers.py` hid Python's own `numbers`. Repaired with `-P` in the start command.
- **Newest `av` package (19.1.0):** does not fit `faster-whisper` 1.2.1. The installer now fixes `av==16.0.1` and a date for the other packages, and must hear one second before it writes `ready.json`. The new installer has not been run from the start; the installed copy was repaired by hand.
- **Measuring beside a full test:** 8 s of speech took 7 minutes, and nothing was measured. Two attempts were stopped or ended without a result.
- **`eleven_v3` for Amjid:** the voice is not trained for it.
- **Whole-archive text search** (`grep -r` in `archive`): takes minutes. Look only in `archive\vp_run\objects\tenant_default`.

## Traps
- **Working copies older than main `cc6e9bf` have the old listener.** It finds `ready.json` but cannot start there; the video goes on and the report says that the listener failed. Make videos only from the new main.
- `DEFAULT_OWNER_VOICE_ID` and `DEFAULT_MODEL` in `providers/elevenlabs.py` are the first voice and `eleven_v3` on purpose: old paid recordings are found with them. The voice in use is in the profiles.
- The voice step does not stop when word times are missing. Look at them after a change of model.
- `VOICE_CHARS_PER_SECOND` in `ledger/estimate.py` stays 16, the faster of Urdu and English, so the estimate is never too low.
- `cli.py` still had an old speed of 12 (about line 656), only shown for old jobs. The file needs a turn. When it goes, take its line out of `KNOWN_COPIES` in `tests/test_speaking_speed.py`.
- ElevenLabs now reports credits, not characters, in `character-cost`. The booking treats them as characters at $0.30 per 1,000. That is still above the real price ($6 for 40,000 credits).
- A fake voice in a test needs a tone and the length of its own text. Silence is a fault.
- If a test does not know a new adapter, refresh the installation: `uv pip install --offline --no-deps -e .`
- Do not run listening beside a full test or a paid run. A video made beside another heavy program may get no list: the listener gives up when one part takes longer than 5 minutes plus 10 times its length, and the film goes on.

- **Run tests `--alone` (`turn.sh`).** A guard in `tests/conftest.py` fails the run when the real spend record changes meanwhile. On 30 December another lead's paid run did that; it was no fault of the tests.

## Must stay
- A paid voice call is never sent twice. A bad part is spoken once more at most, as a new budgeted call.
- A paid key must not be the beginning of another key and has at most 65 characters.
- No copy of a real voice without recorded consent. Checks for silence, loudness and the 15% length limit stay.
- A new speech company needs the owner's yes for its internet address (`config/providers.yaml`).

## Open questions
- After video 3 exists: look first at the words named above for its text.
- Asked for on 31 December through the coordinator, for task V6 only and not urgent: a recording of the owner reading a text (60 s Urdu with some English words and numbers; 30 s English), each with the text. It decides whether own word times fit a client's recording within 0.1 s. Not for copying the voice.
- Owner: how do the hard words in video 1 sound? The list with times is in the report. Ask with a test sheet that plays each place (owner's rule of 30 December; tool and example in `coordination/tools/test_sheet`), also when voices or sound formats are compared.
- Better sound: proposal in `reports/2026-12-30_proposal-better-sound.md` (`wav_48000`, old recordings found by their old key, one trial of at most $0.09). Coordinator, 30 December: it waits for the next voice change, no code now; the paid trial is on the coordinator's list for the owner.
- Numbers in a real video are untested: video 1's script has none.
- The video ends 0.13 s after the last word (Editing).
- Amjid's English speed: 16 is planned, taken from the voice before.
- If a profile gets a fallback voice from another company, the fallback would receive the ElevenLabs voice id. No real profile has one today.
- English words inside Urdu: Latin or Urdu letters? Open until a listening test.
- Notice period: ElevenLabs shows 730 days for Amjid if the voice's owner withdraws it.
