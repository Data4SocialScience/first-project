# Task: finish the setup of the Windows user `codex`

The project was copied to `E:\content-engine` by another Windows user (`L14`). Agents now run as `codex`, and a few tools and settings are still missing. Finish them so the other agents can start. This is a small, exact job: no plan, no helpers and no other changes.

**The owner has approved exactly the steps below by giving you this prompt.** If something else seems necessary, such as administrator rights, another program or a different setting, stop and ask the owner.

## Protect this first
`E:\content-engine\work\platform` holds **uncommitted work that must not be lost**: three changed files and one new test file. Never run `git reset`, `checkout`, `restore`, `stash`, `clean`, `commit`, `pull` or `push` there.

After step 3, and again at the end, run `git -C E:/content-engine/work/platform status --short`. Both times it must show exactly this:

```
 M src/vp/adapters/lipsync_avatar.py
 M src/vp/ledger/service.py
 M src/vp/profiles/targets.py
?? tests/test_presenter_spend_guard.py
```

If it shows anything else, stop and report. Do not repair it.

## Steps
Check each item first, and skip it if it is already done. Run `whoami` before you start: it must be `codex`.

1. **uv:** `winget install --id astral-sh.uv -e --accept-package-agreements --accept-source-agreements`
2. **FFmpeg:** it is already on this PC. Add `E:\content-engine\archive\content-engine-stack\ffmpeg\bin` to the PATH of this user only. Keep every existing entry, do not add it twice, and do not use `setx`, because it can cut off a long PATH. Compare the PATH before and after.
3. **Git, for this user (`--global`):**
   - add `safe.directory` for exactly these four folders, never `*`: `E:/content-engine/work/platform`, `E:/content-engine/work/script`, `E:/content-engine/work/visuals`, `E:/content-engine/work/avatar-engine`
   - `core.longpaths` = `true`
4. **GitHub login for git:** `gh auth status` must show the account `Data4SocialScience`. Then run `gh auth setup-git`. If the login is missing, ask the owner to sign in; do not do it yourself. Never show a token.
5. **Git name and email, for this user:**
   - `user.name` = `Data4SocialScience`
   - `user.email` = that account's GitHub no-reply address, which has the form `<id>+Data4SocialScience@users.noreply.github.com`. Get the id with `gh api user --jq .id`. Do not use a private email address.
6. **Python packages:** in `E:\content-engine\work\platform`, run `uv sync --all-extras --locked`. It may download Python 3.12 and the packages in the project's lock file. If it says the lock file is out of date, stop and report; do not update the lock file.

## Prove that it works
A program that is already open does not see a new PATH. Load the new PATH in your own shell for these checks, and say so in the report.

- `uv --version`, `ffmpeg -version` and `ffprobe -version` answer.
- `git status` works in all four folders, without a "dubious ownership" error.
- `git ls-remote origin HEAD` works in `work\platform` and in `work\avatar-engine`.
- In `work\platform`, without any API keys, run: `uv run --locked pytest -q tests/test_targets.py tests/test_presenter_spend_guard.py`. Report the exact counts. If a test fails, report it and do not change any code.
- The `git status --short` check above gives the same four lines.

## Limits
- Do not open, print or copy anything in `E:\content-engine\keys`. Keys are not needed.
- Make no paid calls, and do not run `vp spend init`.
- Change nothing in the project code, the archive or on drive C, apart from what these steps install or set for this user.
- Do not run the full test suite.

## Report
Write `E:\content-engine\coordination\roles\setup\reports\2026-12-26_setup-codex.md`: each step as done, already done or failed, with the versions, the test counts and anything that is not finished. Do not include the token.

Then tell the owner in at most five lines whether agents can start. Remind the owner to quit the Claude app completely (also from the system tray) and open it again, so that new sessions find `uv` and FFmpeg. Then stop.
