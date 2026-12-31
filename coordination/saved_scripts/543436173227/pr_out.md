**The new stage can save its script in the form the pipeline already reads.** Still not connected. This is the preparation for the turn on `pipeline.py`.

- Segments of at most 15 seconds. The opening line and, in marketing or with a call to action, the closing line are segments of their own.
- Every sentence keeps its fixed id, sources, tone, stressed words and presenter mark (`ScriptSentence`, #66).
- Title, bold opening text, first picture, fact cards and the client's call to action are saved with the script.

Built on #59, and it needs #66. Until both are merged, this page also shows the changes of #66 and of main.

## Proof
- 10 new tests: no sentence is lost, changed or moved, and the fact check sees each one exactly once.
- One area run on this branch, which holds #57 to #59, #66 and main `a1c3b84`: 562 of 563 passed. The failure was a test of #57 that relied on the old speaking speed. It is fixed in #57, and the Script tests were run again on this branch: all pass.
- No model was called. The full suite has not run. CI does not start (billing).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
