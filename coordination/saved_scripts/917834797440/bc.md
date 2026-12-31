Contains #83 and #85 and main `de680fe`; merge those two first, then this.

**Director**
- The profile `openai_elevenlabs_pixabay` switches it on: `edit_planning: {..., model: script}`. "script" means: the model of `script_writing`, so there is one place to change the model. Other profiles are unchanged, and without the word nothing is called.
- Approval 2 gets the director's choices in its bundle. If the automatic edit was used, the check list shows a warning with the reason.
- Lists stay out of the first 8 seconds. The opening text is added after the plan; two texts at once would have stopped the run.

**Music:** the request carries a mood by script style (news `serious`, explainer `calm`, marketing `upbeat`, else `neutral`). **It stays off:** the profile line follows after the owner's yes to the tracks.

**Checked:** 208 tests of the changed files and of everything that uses this profile. **Not checked:** the full suite, a real AI answer, a complete run with this profile.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
