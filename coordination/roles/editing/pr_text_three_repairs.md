For test video 3: three repairs in the editing, found in its rehearsal, and a fourth found by the tests.

**What a viewer sees**
- A split screen the AI editor wished for really comes. Before, both wished ones of the rehearsal were lost to a plan that was better by a hair. When two together cost too many pictures their own words, the one that fits stays.
- The colours stay the same through the whole film. A film of more than 20 clips is made in parts, and the same red came out as 185 to 223 (wanted: 200) from part to part; now 193 to 197 everywhere. Every film is converted to bt709 and marked so.
- The planner gets `keep` from the picture check, so it offers no split screen that would cut off a person's hands or the thing in use. This is the one change in the shared `pipeline.py`, agreed with the coordinator.

- A split screen that has to be broken up, because a window would lose its person, leaves ordinary pictures on the main track with normal cuts. The film was right before too, but the edit check does not look at the track of a window. `test_only_pictures_without_the_person_fade` failed for this reason in two cases, on main `440db5a` as well (since 162). The test is unchanged; the program is repaired.

No limit of a check was changed.

**Checked, no paid call**
- Rehearsal of video 3 planned again from its saved replies: one of the two wished split screens (phrase 5) is in the plan, 94.6 percent of the pictures on their own words. Phrase 4 does not fit, not even alone.
- New tests: colours in films of one piece and of parts, a wished split screen, `keep` handed over.
- Test video 2 made again as a draft in both shapes, before and after the fourth repair (pixel for pixel the same film): edit check and film check pass in both, every picture on its own words, both files marked bt709. The wide film has one split screen (12 to 17 seconds).
- Tests: film group 243 passed (before main `440db5a` was joined, which brought only Script's repair), planner group 454 passed, 2 failed for the reason above. After that repair (in `framing.py`): the two and everything else around split screens, people, text and the whole offline run, 363 passed, none failed. The full suite was not run on this PC.

**Known**
- In that draft the planner had two split screens. The second (28 to 35 seconds) became single pictures afterwards, because a window did not surely keep its person. The planner knows `keep`, but not the faces, so this can still happen.
- The upright draft has no split screen, as before.
- One list text was left out in both shapes: every place would have covered a face. This rule is not new.
- The exact colour conversion costs at most about half a minute more per film minute.
- The colours were measured in our files, not on YouTube or a phone.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
