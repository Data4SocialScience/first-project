The AI director now reads every sentence of a thought, not only the first one.

**The fault (found by Platform in its rehearsal on `5c3a8ce`).** One thought can hold two or three sentences, each with its own picture. The model was given only the sentence of the first picture: in that film 6 of 13 sentences. So pace and treatment were chosen from a part of the text, a list from a later sentence could never come, and the check on lists did not see a later sentence that takes the words back.

**The repair.**
- All sentences of a thought go into the question, each one once.
- The check on lists also looks at the first sentence of the next thought ("That was a rumour").
- New with more text: a name can be said twice in one thought. The list then stands where its names follow each other most closely, and never beyond the end of its thought.

The rules for lists and the menu are unchanged. Planner version 1.9.0.

**Cost and length.**
- **Question:** in Platform's film (71 s) it grows from 757 to 1,216 characters. At the price in `estimate.py` ($0.10 for a million input tokens of gpt-6-luna, counted carefully with two characters a token) that is about 0.003 cents more a film; for a 20-minute film less than 0.1 cents. The amount set aside for the call stays 1 cent. No extra call.
- **Answer:** still one short row for each thought, and the number of thoughts does not change. It grows only where a list is now found: at most four names of up to five words. The limit of the answer (12,288 tokens) is unchanged. How much the model thinks before it answers was not measured, because no real model was asked; that part is paid too, but stays inside the same limit.

**Shown.** Three new tests, all fail with the old code. On the saved plan of Platform's film, with a made-up answer of the model, the missing list ("offices, factories") now comes at 38.1 s, exactly with its words. No real model was asked.

**Tests**, on main `5c3a8ce`: the director, the planner and whole offline films: 243 passed, 0 failed. The full suite was not run. GitHub's own checks do not start because of billing.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
