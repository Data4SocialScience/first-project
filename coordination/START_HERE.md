# Start here: take over the project on another PC

For a coworker (or a new Claude Code account). Everything the coordinator and all leads know is in this folder: rules, the owner's decisions, handovers, reports, tools. **Not on GitHub:** keys, videos, sounds, files over 1 MB, and the running films. Ask the owner (Raza) for the keys; never send or commit them.

## Three rules before anything else
1. **Only one coordinator and one agent per role at a time, over all PCs.** Ask the owner whether the others have stopped.
2. **Paid runs only with the coordinator's written approval (up to $5.00 per sprint; above that the owner's word), and only from one PC at a time.** Each PC has its own spend record, so the limit per sprint would not see what another PC spends.
3. **On the owner's PC the living notes are `E:\content-engine\coordination`.** The folder `coordination` inside a working copy of the program is only the last saved copy: read it, never write in it.

## Set up a new PC (Windows)
All notes and tools name the folder `E:\content-engine`. Use the same place; without a drive E, `subst E: D:\some-folder` makes one until the next restart.

1. Install Git, GitHub CLI (`gh`), `uv` and Claude Code. Sign in: `gh auth login`, then `gh auth setup-git`, with an account that can open both private repositories.
2. Get the program and the engine for the speaking person:
   ```
   git config --global core.longpaths true
   mkdir E:\content-engine\work, E:\content-engine\keys, E:\content-engine\runs
   gh repo clone Data4SocialScience/content-engine-video-pipeline E:\content-engine\work\platform
   gh repo clone Data4SocialScience/talking-avatar-engine E:\content-engine\work\avatar-engine
   ```
3. Make the living notes out of the saved copy, once:
   `Copy-Item -Recurse E:\content-engine\work\platform\coordination E:\content-engine\coordination`
4. Prepare the program: `uv sync --directory E:\content-engine\work\platform --all-extras --locked`
5. FFmpeg 9.0.1 (gyan.dev, essentials): the notes expect it in `E:\content-engine\archive\content-engine-stack\ffmpeg\bin`. Set the user variable `VP_FFMPEG` to `...\bin\ffmpeg.exe` there.
6. Keys, from the owner, in `E:\content-engine\keys\keys.env`, one per line: `OPENROUTER_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY` (in the file but not needed: `COVERR_API_KEY`, `OLLAMA_API_KEY`). For the speaking person also the owner's Hugging Face login. Tests and planning need no key.
7. Free check: in `E:\content-engine\work\platform` run `uv run pytest -q tests/test_targets.py`. The spend record is made by the owner only (`vp spend init`), and only for paid runs.

## Start the coordinator
Open Claude Code in `E:\content-engine\coordination` and type:
> Read and follow E:\content-engine\coordination\HANDOVER.md

It reads `ROUND.md` (what is going on now) and tells you what it understood. It starts nothing before the owner's yes. The session ids in its table belong to the old PC and do not work elsewhere.

## Start a lead
The coordinator starts the leads that have work. By hand, one session per role, same folder:
> You are the Script lead. Read roles\RULES_FOR_LEADS.md, ROUND.md, roles\TURNS_AND_BUDGET.md and roles\script\HANDOVER.md, then tell the coordinator you are ready.

The same for `platform`, `visuals`, `editing`, `voice` and `presenter`. Each lead works in its own working copy under `E:\content-engine\work`: clone the program once more, or `git worktree add`.

## Where to find what
| File | What it holds |
|---|---|
| `ROUND.md` | The current video: goal, state, who repairs, what waits |
| `HANDOVER.md` | The coordinator: job, places, leads, open points |
| `knowledge\INDEX.md` | What we learned the hard way, like a dictionary: open only the page you need |
| `DECISIONS.md` | What the owner decided |
| `roles\RULES_FOR_LEADS.md` | Rules for every agent |
| `roles\<role>\HANDOVER.md` | What each lead knows |
| `progress\progress.html` | All tasks |
| `reviews\LOG.md` | What happened when |

## Save the notes
`bash tools/save_notes.sh "what changed"` puts them on GitHub (branch `docs/coordination-notes`, folder `coordination`); the coordinator brings them into main when no rehearsal is waiting. It stops when a key is in a file.

**Not tried yet:** nobody has done this whole start on a second PC. Write down here what was missing.
