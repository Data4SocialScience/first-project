# What the owner's answers lead to (written 30 December 2026, before the first film sheet was sent)

The questions are the same for every test video (`film_sheet.py`, version 1). A rule here is not changed after the answers are in.

| Question | Answer | What follows |
| --- | --- | --- |
| Your score | 8 or more | The film meets the goal of `ACCEPTANCE.md`. The faults named still go to their leads |
| | 7 or less | No further whole test video before the named faults are repaired |
| Would you publish it? | "after small changes" or "No" | "What should we improve first?" becomes the first task of the lead it belongs to |
| Keep watching after five seconds | not "Yes" | Script and Editing change the opening |
| Pictures show what the video is about | not "Yes, clearly" | Visuals; the number of shots that must show the subject is looked at again |
| How the voice sounds | not "Like a real person" | Voice; another voice or other settings are offered in a listening test |
| Part: pictures fit the words | not "Yes, all" in 2 or more of 5 parts | Visuals repairs the choice before the next film. In 1 part: only that picture is explained |
| Part: right moment | "Too early" or "Too late" in any part | Editing; Platform compares with the measured 75 % alarm and proposes a higher number |
| Part: captions | "Hard to read" in any part | Editing. "Wrong words": Voice and Platform compare captions and script |
| Part: every word spoken correctly | not "Yes" in any part | Voice; the word named goes into the list of difficult words |
| Upright: something cut off | not "No" | Editing (which part of the picture is chosen) |
| Upright: captions | "Mostly" or "No" | Editing |

The coordinator checks the sheet first and hands it to the owner. The owner's answers are saved as `answers.txt` beside the sheet, word for word;
`film_sheet.py --answers` puts them into `roles\platform\reports\film_scores.csv` together with the name and the SHA-256 of the film.
Only the owner's own answers are entered as the owner's.
