# Setup for the other Windows user (once)

Run these in PowerShell while signed in as that user.

1. **Tools:** `git --version`, `gh --version`, `uv --version`. Git and GitHub CLI are installed for the whole PC. If `uv` is missing: `winget install astral-sh.uv`.
2. **GitHub:** `gh auth login` and then `gh auth setup-git`, with an account that can open the two private repositories.
3. **Allow git in these folders** (they were created by another Windows user, so git refuses them at first):
   - `git config --global --add safe.directory E:/content-engine/work/platform`
   - the same for `work/script`, `work/visuals` and `work/avatar-engine`
   - `git config --global core.longpaths true`
4. **FFmpeg:** add `E:\content-engine\archive\content-engine-stack\ffmpeg\bin` to this user's PATH.
5. **Python packages:** in the working copy, `uv sync --all-extras`, then `uv run pytest -q tests/test_targets.py`. If uv cannot change files in `.venv`, delete only the `.venv` folder in that copy and run it again.
6. **Write test:** create and delete a file in `E:\content-engine\coordination\roles\platform\reports`.
7. **Keys:** not needed for tests or planning. For paid runs, which need the owner's OK, load `E:\content-engine\keys\keys.env`.

8. **Git name:** commits need `git config --global user.name` and `user.email`. Earlier commits use the name `Data4SocialScience`.

9. **FFmpeg for the pipeline code:** set the user variable `VP_FFMPEG` to `E:\content-engine\archive\content-engine-stack\ffmpeg\bin\ffmpeg.exe`. PATH alone is not enough: the code looks in the `L14` profile first and stops there.

**Status for the user `codex` (26 Dec 2026):** all steps done and checked. Quit and reopen the Claude app once, so new sessions see the settings.
