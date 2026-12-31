# Report: pictures for the first real video

Visuals lead, 28 December 2026. No model call, nothing spent.

**Built:** [pull request 84](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/84), commit `2367735`, on top of [51](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/51) (`4ddf3a9`). Merge 51 first.

## What a real video gets
1. One text call reads the whole script. It sets one place, light and mood for the video, and gives three picture ideas for every shot.
2. The clips found for all ideas compete on the words being spoken. The search word is no longer part of the question.
3. The checker of Test A looks at the first seconds of every chosen clip (up to 7). A wrong clip is replaced, at most twice. What is weak or unchecked is marked, so that the person sees it at approval 2.
4. A related clip comes before a text card.
5. The search waits at Pixabay's limit. Before, a video with many shots could stop there.

## Why this way
Test A: the models let only 2 of 26 clearly wrong items through, once each, and missed mood. So a model may only throw out or mark. The mood is asked for before the search, and the owner has the last word.

## Checked
New tests with fake answers, and the existing tests of the picture step, own media, session and preview. All pass. No old test was changed; the older ones run with the new step switched off, because they count model calls.

## Not checked
- How good the pictures really are. In our profiles the model for pictures is `gemma4:31b` from Ollama. **It was not in Test A.**
- Time. More searches and looks: I expect 5 to 8 minutes for a one-minute video. Not measured.
- The full test suite.

## Money
With Ollama the spend record counts $0.00. With `gpt-4o` I estimate 15 to 30 cents more per minute. After pull request 82 no profile uses `gpt-4o` for pictures.

## Open
| For | What |
|---|---|
| Coordinator | Merge 51 and then 84 before the first real video, after the full tests |
| Coordinator | May I run only the picture step once with Ollama, on the script of the first video, before the voice is paid? $0.00 in the spend record. The owner would see the pictures on one page |
| Script | 82 and 51 add the same OpenRouter lines in `providers.yaml`; the second one to be merged has a small conflict |
