# What the answers mean (written on 31 December 2026, before the sample; not to be changed afterwards)

The three texts: friend from today's writing model (`friend_cheap`), teacher with the new rules (`teacher_cheap`), friend from a better model (`friend_better`). `key.json` says which letter is which. It stays with us.

A friend text is **good** when all three hold: "Would you use this text" is "Yes, as it is" or "After small corrections"; "sounds like a friend" is "Yes" or "Partly"; and the fact check refused no sentence of it.

| Answers | What follows |
|---|---|
| `friend_cheap` is good | The next video uses the friend style with today's model, also when the better model is liked more. The owner is told the difference in price and may choose |
| only `friend_better` is good | I propose that model for the writing steps, with its price per video. The owner decides |
| no friend text is good | The next video does not use the friend style yet. The named words are repaired, then a new small sample |
| `teacher_cheap` "No" to "use" | The teacher keeps its place as a style, but its new rules need work too |
| the teacher sounds more like a friend than the friend texts | The friend instruction does not work; it is rewritten before anything else |

Every word the owner names goes into `SAY_INSTEAD` in `src/vp/scripting/examples.py`, in every case.

One topic and one reader: this decides the next video, not whether the style is good for every topic.
