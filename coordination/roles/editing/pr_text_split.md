A split screen never cuts away the person that the sentence is about.

**The fault.** In a wide film, clips side by side always showed the middle of each clip; nobody looked for people. In test video 1, planned again, a person in a field was cut away and only an arm remained. In an upright film the part follows the faces, but without a found face it was also just the middle.

**The repair, in `framing.py`.**
- In a wide film the later windows now also show the part with the person.
- A split screen stays only when the most important face is surely whole in every window at every moment looked at, or when the windows show nearly the whole clip.
- "No face found" is no proof that nobody is there. Then, and when the face finder does not work, the same clips follow each other full screen, at the same moments. Cuts and timing do not change.

**Two faults found on the way, both repaired.**
- A face at the very edge of a clip counted as "cannot be whole", so the middle was shown and the person was lost, also in upright films. In the upright test video 1 this moves one picture of 18, by 1 % of the width.
- The face finder failed now and then (1 of 5 tries) when several threads loaded its model at the same moment. The program loads it once before, so no video was hit; a lock now makes it safe.

**What you will see.** Fewer split screens: things without a person (an X-ray, a laptop) no longer stand side by side when that would cut them. In test video 1 both split screens go, in the wide and the upright film.

**Tests.** On the new main `94527fb`: 140 passed, 0 failed (split screens, people in view, recipes and rhythm, director, own sentences). Before the move to the new main also the presenter, the pipeline with the new editing, text on screen and captions off the mouth: 98 passed, 0 failed. New tests in `test_split_screens_keep_people.py`, with drawn people and rendered pictures. The whole suite was not run.
One existing test was given something: `test_recipes_reach_the_timeline_and_no_clip_is_used_twice` uses clips without a picture, where split screens now go off. It gets a person in the middle of each clip; what it demands is unchanged.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
