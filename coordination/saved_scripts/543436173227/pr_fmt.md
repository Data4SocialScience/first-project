**One agreed shape for a spoken sentence, so Voice, Presenter and Editing can point at the same line.** Nothing produces it yet; the new script stage will.

`ScriptSentence`: a fixed id, the text, its sources, a tone, words to stress, and whether the presenter is on screen. It is saved in the existing `sentences` list of a segment. `ScriptSegment.spoken_sentences()` reads it back.

- Older scripts load as before, and `spoken_sentences()` is empty for them.
- A word to stress that is not in the sentence, an empty id or text, and a misspelled field are refused.
- The fact check already reads these entries; a test shows it.
- Editing's quote mark (plain, denial, doubt, source, limit) is **not** in here, because the owner has not decided on the AI director. It fits later as one optional field.

## Proof
6 new test functions, plus the contract and voice-fault tests: all pass. `ruff` and `mypy` are clean. The full suite has not run. CI does not start (billing).

This does not depend on #57 to #59 and can be merged on its own.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
