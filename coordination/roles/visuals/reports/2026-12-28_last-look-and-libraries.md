# Pictures: last look, photos, new clips every time, Coverr

Visuals lead, 28 December 2026. Pull request 96 (`c39e2d2`). Offline work only. Nothing was spent, no model was called.

## What the system now does
1. **Last look after the cut.** The cut decides which words are heard over which seconds of a clip. Each library picture is now checked once more against exactly those words. One that goes against them is exchanged, and the edit is built again. If this look cannot finish, the pictures stay and the report says so.
2. **Clips differ from video to video.** A new video leaves out the library clips of the client's last twelve finished videos. So the three test videos on the same topic do not share clips when they run one after the other. Clips of videos made before this change are not known.
3. **No worn symbols.** The picture ideas must avoid what every video on a subject shows (for AI: glowing brain, robot hand, floating code) and show real people, work and places.
4. **Real photos** come only after every clip idea, before the calm shot of the video's world. They move slowly in four different ways.
5. **The checker sees the real cut-out.** In a 9:16 video it now judges only the middle part of a wide clip, which is what the viewer sees.
6. **Coverr is connected:** licence check, credit in the post text. It is still off, because no real request was ever made.

## Not done, and why
- **The rendered preview itself is not looked at.** The last look reads the edit. Text or a face that is covered is not found. Captions in the picture would tell the checker the words and spoil its blind look; those two questions need their own small test first.
- **The client's own clips by meaning:** not built. The three test videos have none. Today the system compares the first five files for each shot.
- **Real quality is not measured.** All answers in the tests are made up.

## The free trial (P11): exactly what it does and books
Script: `roles/visuals/picture_trial.py`, rehearsed offline. It runs only the picture step for 15 shots on "the impact of AI on society" and makes one page with every picture, its words and the verdicts.

| | |
|---|---|
| Services | Ollama Cloud (gemma4:31b), Pixabay, Openverse; at the end three Coverr searches and one download, which no model sees |
| Limits in the script | at most 200 model answers and 600 searches or downloads, then it stops |
| Books | $0.00. Every call is entered with 0 cents, so the $4.00 a day and the $11.50 are not touched |
| Approval file | `coordination\approvals\picture-trial.json`: provider `ollama_cloud`, `max_budget_minor` 1 (the smallest number the program accepts), USD, purpose, `approved_by`, `expires_at` |
| Keys read | OLLAMA, PIXABAY, COVERR; never printed |
| Not included | voice, script, video, publishing |

It answers three things: do the pictures fit better, how often would a run stop, and does Coverr's real answer look like its documentation. If it does, Coverr goes on by default.
