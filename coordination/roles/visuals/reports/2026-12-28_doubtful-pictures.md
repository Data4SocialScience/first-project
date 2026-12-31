# Report: the system answers its own doubts about pictures

Visuals lead, 28 December 2026. [Pull request 84](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/84), on top of 51. No model call, nothing spent.

## What happens to a doubtful picture now
A picture counts as good only when two different looks agree: the comparison (words, light, mood) and the checker (mistakes). One more look at all pictures finds those from "another film". If one of them doubts, the system tries in this order:
1. the next clip for the same ideas;
2. new ideas, written with the knowledge of why the last one failed;
3. an idea that already fits another shot with the same words;
4. a calm shot of the video's world.

A picture against its words is never shown. One doubtful shot is always allowed. If more than a quarter of the shots stay doubtful, the run stops before the voice is paid, and names the shots and the reasons.

## Not known yet
- **How good the pictures are, and how often a run stops.** Everything is tested with made-up answers. The limit of a quarter is the one that approval 2 already uses for its warning; I have not measured it.
- The full test suite has not run.

## Open
| For | What |
|---|---|
| Coordinator | Full tests, then merge 51 and 84 |
| Coordinator, owner | One run of only the picture step on the topic "the impact of AI on society" with Ollama: approval file, $0.00 in the spend record. This is the cheapest way to see if the pictures are better |
| Coordinator, owner | Approval file for the free Coverr test |
| Coordinator | When do I get `render_adapters.py` (one line for the Coverr licence) and `pipeline.py` (post credit, and later the last look at the preview)? |
