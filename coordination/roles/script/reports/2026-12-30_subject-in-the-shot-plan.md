# The subject in the shot plan: before and now

30 December 2026, Script lead. Free, no paid call.

**Read this first:** the program code is real, the answers of the model are not. I (Claude) played the model by hand for every column except "Before" of video 1, which is its real saved plan. So the tables show what the new rules ask for, and that the program keeps it. They do **not** show how well the paid model follows them. **Bold** = I judge that the scene shows the subject.

## Artificial intelligence (the real script of test video 1)
Before 1 of 18 scenes, now 7 of 18. Every part now has at least one; before, only part 5 had one. Five of the seven are clear (chatbot, voice assistant, face recognition). The data center and the medical scan need the words next to them.

| Shot | Words (short) | Before | Now |
|---|---|---|---|
| 1 | part 1, 2 | finance office | finance office |
| 2 | part 1, 2 | healthcare worker | **chatbot screen** |
| 3 | part 1, 2 | classroom | classroom |
| 4 | part 3 | finance office | clinic |
| 5 | part 3 | healthcare worker | doctor |
| 6 | part 3 | teacher | **medical scan** |
| 7 | part 4 | office workers | city office |
| 8 | part 4 | woman | **voice assistant** |
| 9 | part 4 | rural community | rural woman |
| 10 | part 4 | office workers | city office |
| 11 | part 4 | woman | **voice assistant** |
| 12 | part 4 | rural community | rural woman |
| 13 | part 5 | office workers | **data center** |
| 14 | part 5 | woman | **face recognition** |
| 15 | part 5 | **data center** | job interview |
| 16 | part 6 | community gathering | village |
| 17 | part 6 | teacher | **chatbot** |
| 18 | part 6 | computer | smartphone |

Parts 3 to 6 say little that can be seen, because the script itself names only fields and groups of people. The new rules for the words change that in new scripts, not in this one.

## Why cities flood in heavy rain (no technology, short script by me)
Before 0 of 18, now 8 of 18. "Before" is my own guess at what the old rules bring, so it proves little.

| Shot | Words (short) | Before | Now |
|---|---|---|---|
| 1 | part 1, 2 | city skyline | **heavy rain** |
| 2 | part 1, 2 | commuters | **street flood** |
| 3 | part 1, 2 | umbrella | **storm drain** |
| 4 | part 3 | car park | car park |
| 5 | part 3 | gardener | **rainwater** |
| 6 | part 3 | soil | soil |
| 7 | part 4 | old city | old street |
| 8 | part 4 | street cleaner | **flood water** |
| 9 | part 4 | waste | waste |
| 10 | part 4 | old city | old street |
| 11 | part 4 | street cleaner | **flood water** |
| 12 | part 4 | waste | waste |
| 13 | part 5 | residential area | **flooded houses** |
| 14 | part 5 | family | family |
| 15 | part 5 | front door | front door |
| 16 | part 6 | park | park |
| 17 | part 6 | worker | worker |
| 18 | part 6 | grass | **puddle** |

Here I noticed that my first rule, exactly one such scene per part, was too strict: a flood can be seen everywhere. The rule is now "at least one".

Same shots twice (7 to 9 and 10 to 12) are not new: a part with two sentences gets its three scenes twice. Visuals' step gives every shot its own idea, so this matters only when that step gives no answer.

Run it again: `E:\content-engine\work\script\.venv\Scripts\python.exe roles\script\tools\show_subject_in_plan.py <folder of the code>` with `PYTHONUTF8=1`.
