A client's own clip may be any length (owner's decision, 28 December). Its seconds do not count in the rhythm check; our own cuts around it stay strictly checked. Built as in `plans/PROPOSAL_long-client-clips.md`.

**How it works**
- The check leaves the client's seconds out, as if they were cut from the film. The picture before and after is judged by itself. After a clip at the start, our own first change must come within 3.5 s.
- The planner knows the clips and cuts around them. Planner, compiler and check use the same code (`vp/client_clips.py`), so they cannot disagree.
- Only clips marked as the client's that fill the picture are left out. A small window beside our picture counts as before.
- The comparison with the client's last three videos leaves the client's seconds out too, so two videos with the same client intro are not "alike".
- If client clips fill more than half of the video, approval 2 shows a note. It stops nothing.
- `pipeline.py`: one line, the real length of the clips for the planner.

**An older fault, found by looking at the finished film and repaired here:** our next cut covered the rest of a client's clip. Of a 10 s clip the client would have seen 1.5 s. It was already so in December. The old check only looked at the track, not at the picture. Client clips now always lie on top; a test on real pixels holds that and fails with the old order.

**Proof**

| Test | Result |
|---|---|
| 60 made-up videos in each of the 5 styles, 16 cases (4,800 in all): clips of 3, 6, 10 and 20 s at the start, in the middle and at the very end; two apart; two directly after each other; two close together; more than half of the video | none is stopped |
| A picture of ours that stays 9 s, before or after a client clip | stopped |
| The four December videos | still flagged |
| Two rendered films with a 10 s client clip (at 12 s and at the very start), measured from the file | pass; the clip is seen for its full 10 s |
| Related tests | 534 pass, 84 of them new; 6 skipped (they need the presenter package); 1 fails only on this account (it reads a file in another user's home folder) |

**Not checked:** the full suite, a live run, a real client's clip.

**Different from my proposal:** no footage is saved. The number of our pictures is fixed before the cut, so under a 20 s clip 3 to 4 of 15 news pictures stay unseen. They cost no money. Asking for fewer pictures would need a change in the shot plan.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
