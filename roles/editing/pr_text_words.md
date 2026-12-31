Each picture is shown while its own sentence is spoken.

**The fault.** The owner found the new version of test video 1 worse than the old one, and was right. A picture is chosen for a sentence, but the planner could show it up to 12 s away from it. In the new version pictures stood with their own sentence for 33 % of the time (old: 89 %), in a completely new film for 44 %. No check noticed it.

**Why.** Three things pushed pictures away, one after the other: the search for enough change of pace, the pictures that since 123 have a sentence of their own, shared out without its length (7 s with one picture, 3.5 s with two), and last the quick opening (124).

**The repair, in `recipes.py`.**
- Every second a picture stands away from its sentence now costs in the search, more than an uneven length or a slow opening.
- Plans are ranked: passes the finished-file check, then pictures with their words, then pace, then a quick opening.
- Only when no such plan has enough change of pace do later rounds make it cheaper, step by step.
- When the first good plan still shows more than about 12 % of the film with other words, the search goes on for up to two more rounds.

**The check.** `pictures_with_their_words` in the edit check reads the finished edit, wide and upright, not what the planner says about itself. Below 75 % the owner gets a warning at the second approval; below 50 % the edit stops. A sentence that was not found in the voice is reported.

**No check is weaker.** The finished-file check (opening, longest picture, pace) is untouched.

**Measured, free, on plans** (share of the time a picture is shown with its own sentence; pictures at least half):

| | Before 124 | main `e98c441` | This branch |
|---|---|---|---|
| Test video 1, planned again | 65 % (13 of 18) | 33 % (5 of 18) | 98 % (18 of 18) |
| Kept film of the free rehearsal (`replan.py`) | 48 % (8) | 44 % (9) | 89 % (17 of 18) |
| 23 narrations of 20 to 180 s, news style of video 1: mean / worst | 66 / 19 % | 89 / 67 % | 98 / 92 % |
| the other four styles: worst | 39 to 62 % | 54 to 87 % | 91 to 97 % |
| 96 harder made-up films (short and long sentences with one to three pictures): worst | not measured | not measured | 86 % |

All 115 plans pass the rhythm check. The old film of 29 December had 89 % (17 of 18).

**The price.** In the news style the opening is clearly slower than wished in 1 of 12 films; the check on the first change is unchanged and passes. Planning a 20-minute film takes about 5 s, a difficult one-minute film up to 4 s.

**Split screens in test video 1.** Planned again, video 1 gets two split screens (0:16 and 0:39) that the old film did not have. The second one cuts the person in the field away: when no face is found, a split screen shows the middle of the clip. That fault is older than this change and is not repaired here. It gets its own pull request, before test video 2. The film shown to the owner was made without split screens.

**Tests.** All test files that touch the planner or the edit check: 504 passed, none failed, on `f34b812`. New: `tests/test_pictures_with_their_words.py`. No existing test was changed. The full suite and a whole free rehearsal were not run. Nothing was spent.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
