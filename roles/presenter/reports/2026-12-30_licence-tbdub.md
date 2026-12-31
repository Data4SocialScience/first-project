# TBDub: may we use it in paid client videos?

Read at the source on 30 December 2026 by the Presenter lead (a Claude session, not a lawyer).

**Yes. Every part has the Apache License 2.0, which allows paid use. The licence asks for no name, logo or note in the video.**

| Part | Licence | Page read |
|---|---|---|
| TBDub code, version `19e18e4b` | Apache 2.0 | https://github.com/TaoLiveAIGC/TBDub/blob/19e18e4ba8e2a19e6716cb38110ee2de1dae9bb3/LICENSE and `README.md`, `NOTICE.md` there |
| TBDub weights, version `b1ac4369` (still the newest) | Apache 2.0 | https://huggingface.co/TaoLiveAIGC/TBDub |
| Image part `Wan2.2_VAE.safetensors`, taken from KlingTeam/X-Dub, version `c84e9612` (still the newest) | Apache 2.0 | https://huggingface.co/KlingTeam/X-Dub and https://github.com/KlingAIResearch/X-Dub |
| The origin of that image part: Wan2.2 (Alibaba) | Apache 2.0 | https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B, section "License Agreement" |
| Listening part: HuBERT large (Facebook) | Apache 2.0 | https://huggingface.co/facebook/hubert-large-ll60k |
| Code TBDub builds on: DiffSynth-Studio | Apache 2.0 | https://github.com/modelscope/DiffSynth-Studio |
| Face finder: MediaPipe (Google) | Apache 2.0 (code) | https://github.com/google-ai-edge/mediapipe |

## What it means for us
- **Videos for clients:** allowed. Wan2.2 says in its own words that it claims no rights over what is made with it.
- **If we ever hand the program or the model files to someone:** the licence text, TBDub's `NOTICE.md` and a note about our changes must go with them (licence, section 4). Selling only videos is not that.
- **Use of the makers' names:** not as our own brand or as a recommendation by them (section 6).
- **No guarantee** by the makers if something goes wrong (sections 7 and 8).

## Conditions beside the licence
- TBDub's page: for "research and authorized applications"; the user is responsible for the person's consent, the law and the platform's rules. So the signed permission stays needed for client videos.
- X-Dub's page supports clear marking of AI-made content. That is a wish, not a condition.
- **YouTube:** creators must say so at the upload when AI makes a real person appear to say something they did not say. That is the mark in YouTube Studio. Our program already sets it for a video with a speaking person (`containsSyntheticMedia`, in `render_adapters.py`); no real upload has proven it yet. https://support.google.com/youtube/answer/14328491
- **Viewers in the European Union:** Article 50 of the AI Act asks to disclose such videos of real people; the page shows changes by the "omnibus" law. A lawyer should look at it before EU clients. https://artificialintelligenceact.eu/article/50/

## What I could not find
- With which videos the makers trained TBDub and X-Dub. Their pages do not say. The licence still stands, but nobody promises that all training material was cleared.

For the settings file (`model_licence`): licence "Apache-2.0", evidence = this file. **`checked_by` needs the name of a person who has looked at these pages; I do not fill it in.**
