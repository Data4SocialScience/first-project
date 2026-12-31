A video could be finished and paid for without the person who was asked for. This refuses two such cases at the start.

**Merge after #54 and #67.** The corrected style note is only true with #54 (on `main` today `task15_news` still has 3-4 s shots). The example kit writes the `presenter` line only with #67; without it, its briefs are refused.

## Change
1. **`brief.py`:** a brief with a `lipsync` part but no `presenter` line is refused with a clear message. One test kept this allowed on purpose for older briefs; it now expects the refusal, with the reason beside it.
2. **`session_driver.py`:** `presenter footage` and `presenter photo` are refused before the cap question and before any job, whether they come from the prompt or the owner profile. The message says it is not connected yet.
   - Also refused: the same words in a prompt without ` | `, and typed as a correction at approval 1. Both were read as topic text and ignored. A topic that really contains these words can start with `presenter off |`.
   - The confirmation of a paid run no longer offers footage and photo.
3. **Note above `_DEFAULT_MARKETING_STYLE`:** corrected, the setting is unchanged.

Runs without a presenter, the offline mode and the offline rehearsal start as before; there is a test for each.

## Proof
- Before the change, the new tests failed on `main` (a1c3b84): the refused prompts ended as `delivered`.
- Now: `289 passed, 12 skipped` for the session, brief, one-prompt, script-stage, presenter and lipsync tests. `ruff` is clean, `mypy` has no errors in the two files.
- Two older tests asked for a photo presenter to reach a later step. They now reach the same step through the lip-sync profile. The check that `photo` is written as a word moved to the offline test.

## Still open: a third way to lose the person
**The real shot planner (`ollama.py`) always plans stock footage** and does not read `allowed_visual_sources`. With a hand-written brief for `vp run`, a paid full-frame video is still made without the person, even with the presenter profile. The same happens with `presenter: footage` on a profile where the presenter is switched off. The guard belongs in `pipeline.py`, after the shot plan and before approval 1; that file was not mine to change.

The full suite has not run. No paid calls were made.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
