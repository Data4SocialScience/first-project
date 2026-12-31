# Setup of the Windows user `codex` (2026-12-26)

**Result:** all six steps are done. The test check failed at first and passes after one added setting, `VP_FFMPEG`, approved by the owner (see "Follow-up" below).

`whoami`: `desktop-egm8bdc\codex`

## Steps

| # | Step | Result |
|---|---|---|
| 1 | uv | Done. uv 0.14.0, installed with winget. |
| 2 | FFmpeg on the user PATH | Done. FFmpeg and FFprobe 9.0.1. |
| 3 | Git `safe.directory` (four folders) and `core.longpaths=true` | Done. |
| 4 | GitHub login for git | Login already present (`Data4SocialScience`). `gh auth setup-git` done. |
| 5 | Git name and email | Done. `Data4SocialScience`, `124399560+Data4SocialScience@users.noreply.github.com`. |
| 6 | `uv sync --all-extras --locked` | Done. CPython 3.12.16, 47 packages. The lock file was accepted. |

uv and `uv sync` were run in the app's Terminal panel, so that their AppData folders are not private to the Claude app.

### User PATH

Before (at the start):

```
%USERPROFILE%\AppData\Local\Microsoft\WindowsApps;
```

After (winget added the uv folder, step 2 added the FFmpeg folder):

```
%USERPROFILE%\AppData\Local\Microsoft\WindowsApps;C:\Users\codex\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe;E:\content-engine\archive\content-engine-stack\ffmpeg\bin
```

The value type is still `REG_EXPAND_SZ`. `setx` was not used.

## Proof

The new PATH was loaded into the shell by hand for these checks.

| Check | Result |
|---|---|
| `uv --version`, `ffmpeg -version`, `ffprobe -version` | Passed |
| `git status` in the four folders | Passed, no "dubious ownership" |
| `git ls-remote origin HEAD` in `platform` and `avatar-engine` | Passed |
| `pytest -q tests/test_targets.py tests/test_presenter_spend_guard.py`, first run | **Failed: 8 passed, 0 failed, 4 errors** |
| The same, after `VP_FFMPEG` was saved | **Passed: 12 passed, 0 failed, 0 errors** |
| `git status --short` in `platform`, after step 3 and after each later test run | Passed, the same four lines |

## Follow-up: `VP_FFMPEG`

### Why the first run failed

All four errors are in `tests/test_presenter_spend_guard.py`, during fixture setup:

```
PermissionError: [WinError 5] Access is denied: 'C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe'
```

`work\platform\src\vp\media\ffmpeg.py:18` names that path. `codex` may not read the `L14` profile, so the check at line 29 raises an error and the PATH fallback is never reached.

The code reads `VP_FFMPEG` first. As a diagnostic, the same two test files were run once with `VP_FFMPEG` set for that process only: 12 passed.

### Fix applied, with the owner's approval

The user variable `VP_FFMPEG` of `codex` is now `E:\content-engine\archive\content-engine-stack\ffmpeg\bin\ffmpeg.exe`. No code was changed.

The two test files were then run again: **12 passed**. The path was not typed in for this run. The shell was open before the change, so the saved value and the saved PATH were loaded into it from the user's settings.

`ffmpeg.py` still names the `L14` path. Any user without `VP_FFMPEG` who cannot read that profile will get the same error.

## Not finished

### Other paths into the `L14` profile (not tested)

- `work\avatar-engine\config\experiment.json` points to `hf_cli`, `hf_cache_dir`, `ffmpeg` and `ffprobe` under `C:\Users\L14`.
- `work\platform\tests\test_p2_remediation.py` (lines 527 and 534) expects paths under `C:\Users\L14`. It was not run.

## For the owner

Quit the Claude app completely (also from the system tray) and open it again, so that new sessions find `uv`, FFmpeg and `VP_FFMPEG`.
