Four small changes in the picture step before test video 3 is made anew. Its text will probably tell of real people, and its topic (work at a laptop) is the one where one library film stands under several numbers.

1. **A made picture never stands for a real person, also when only the sentence before names that person.** The order for a made picture knew only the words of its shot. "She now earns more" told it of nobody real. It now gets the words before and after as well, only to understand who is meant.
2. **Found pictures of a real case show no stranger's face as that person.** The picture editor's instruction asks there for the work, the thing made or sold, the place, hands, a back or people from afar. No check became stricter or looser.
3. **One film under two numbers counts as the same place again.** So far only the maker, the tags and the numbers were compared. Now the small previews that are loaded anyway are compared too. Such a clip goes behind all others that fit; it is never forbidden. Measured on 456 real previews (103,740 pairs): the same film 1.0, the first wrong pair 0.83, limit 0.88.
4. **The first three pictures are chosen to hold the viewer** (owner, 1 January 2027: the film should hold the audience's attention). Both the search for real footage and the orders for made pictures now ask there for the most telling moment of the words: near, in the middle of the action, each one clearly different, never only an empty room, a desk or a device. It must still show what is said, without exaggeration. The checks stay the same.

**Also repaired:** one line in `_run_step5_to_7` of `pipeline.py`. Since the made pictures (`a6de74a`) that test failed, because it runs the step without a checked profile. Real runs always set it, so no film was affected. The test is unchanged.

No new paid question, no new search. Files: `visuals/made.py`, `visuals/direct.py`, `visuals/frames.py`, `visuals/settle.py`, `providers/pixabay.py`, `pipeline.py`.

Not proven: how the real model follows points 1, 2 and 4; that needs paid questions. Tests: all tests that touch the picture step ran on `f7d3e55`; one failed, `test_pipeline_caps_stock_downloads_at_12`. After the repair above it passes, together with the 14 test files around the changed line (211 tests on `680b251`). The rest of the picture tests were not repeated after that one line, and the branch was not run together with the newest main (166 touches only the script step; no conflict).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
