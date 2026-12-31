# Research: visuals

Visuals lead, 26 December 2026. Everything here was only read or looked at. Nothing was installed, and nothing was spent.

**How links were checked.** "Me" = I opened the page or file myself. "Helper" = a helper read the page, and I only checked that it opens. Licence remarks are my reading, not legal advice.

## 1. What is wrong today

### Baseline
The numbers are **the owner's own answers of 27 December** (`tests/visual_eval/owner_labels.json`, pull request 51), given while watching each clip with its words. My own draft had 24. We differ in 7 of 35 shots, so even two people agree on only about 80%.

| Video | Shots | Fit the words | What the system said |
|---|---|---|---|
| Coffee, `job_da6671ebd847` | 11 | 7, and 1 unsure | 8 of 11 picture scores were 9 out of 10 |
| Herbs, `job_17dc9cdef434` | 12 on screen | 4 | "15/15 good" |
| Walking, `job_13cd3534832d` | 12 on screen | 9 | "15/15 good" |
| **Total** | **35** | **20 (57%)**, 14 do not fit, 1 unsure | |

### Why bad shots got through

| # | Cause | Where | Example |
|---|---|---|---|
| 1 | **The check asks the wrong question.** It scores whether the picture shows the *search word*, not whether it fits the *sentence* | `_scene_vision_prompt`, `providers/pixabay.py:384` | The run log lists the subject "boiling water". A hot spring is boiling water, so it passes |
| 2 | **When nothing is found, the search word is replaced, and the check then uses the new word.** The question is changed until the answer is yes | `rerun_scene_subject`, `pixabay.py:1673` | Walking: the substitute word was "clothing". A boxing glove is clothing (likely cause; the job database is not on this PC). Herbs: "sunlit windowsill" became "window view" |
| 3 | **Pictures are planned before the voice exists, for a block of sentences.** Cuts are made later, so the words move away from the picture | `complete_visual_beats` and `story_plan`, `visual_story.py:372`, `:579` | I replayed a saved herbs run (`job_1cda155ea853`, not the video in the table): one shot covers "a few easy steps. Basil and mint thrive in small pots on a sunny". In the walking video, "walking with a friend" starts over a close-up of lips |
| 4 | **Every block must be wide, medium, close,** in that order. That forces three pictures where the text may need one or two | `validate_intents`, `visual_story.py:44` | Filler shots |
| 5 | **Every search word must be in the clip's tags.** Good clips with other tags are never looked at | `hard_tag_match`, `visual_story.py:479` | "caring for herbs" and "sunlit herbs" ended as text cards |
| 6 | **Only one small preview picture is judged,** and the video always uses the clip from second 0 | `review_batch`, `pixabay.py:1247`; `in_s = 0.0` in `edit_adapters.py` | The skateboard is easy to miss in one small picture |
| 7 | **Nobody looks at the finished video.** The edit check tests order and repeats, not meaning | `render_adapters.py:530` onwards | Snow in "six hours of sun" |
| 8 | **The last step is a text card** | `_title_card`, `pixabay.py:1820` | Three cards in a row |

### Is the stock library the limit?
**Partly, but the code comes first.** I looked at a few search pages by hand.

| Search | Result |
|---|---|
| Pixabay, "basil pot" | Pots of basil on a sunny windowsill among the first results. **Our system used this library and chose a cactus** |
| Pixabay, "child homework" | Usable, but mixed with cartoons |
| Coverr, "child homework" | The first row fits well: parent and child at the table, writing |
| Pexels, "pakistani mother helping child homework" | Very good for homework, but the families do not look Pakistani |
| Storyblocks, "pakistani mother child homework" | 168 results; the first ones do not look Pakistani |

The real gap is **South Asian people and homes**, plus exact things (a thermometer at 93 °C) and events. Better searching will not fix that. AI pictures or a paid library can.

All five real videos used Pixabay and Openverse only. Pexels is in the code, but Pexels gives out no new keys at the moment.

## 2. Open-source video makers

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) (me: `material.py`, `llm.py`) | Very popular; many sources, including Coverr | Search all sources at the same time; a failed download is replaced by the next result for the same word. **In the code I read, it never compares a picture with the words** | MIT, yes | Yes | Learn. Popular, but not a solution for matching |
| [MoneyPrinterTurbo-Extended](https://github.com/Asad-Ismail/MoneyPrinterTurbo-Extended) (me: README) | Ranks clips by meaning instead of at random | Confirms the idea of ranking by meaning. The final choice is still a similarity number | Licence not checked | Unclear | Learn |
| [ViMax](https://github.com/HKUDS/ViMax) (helper) | Makes two versions of a key picture and lets a vision model choose | Two candidates and one judge for AI pictures | MIT, yes | Yes, news 25 Dec 2026 | Learn |
| [VideoAgent](https://github.com/HKUDS/VideoAgent) (helper) | Cuts the user's own footage into shots, describes each one, and searches by meaning | The same method for **client clips** | MIT, yes | Yes, news 22 Dec 2026 | Learn |
| [OpenMontage](https://github.com/calesthio/OpenMontage) (me: README) | Searches open archives by picture content; the storyboard is an approval step before rendering | Approve pictures as a contact sheet, before the expensive step | **AGPL-3.0: do not copy code** into a closed product | Yes | Learn the idea only |
| [MoneyPrinterV2](https://github.com/FujiwaraChoki/MoneyPrinterV2) (helper) | One picture per scene | Nothing new | AGPL-3.0: no | Unclear | Skip |
| [short-video-maker](https://github.com/gyoridavid/short-video-maker) (helper) | Simple Pexels search | A warning: with no match it uses "nature, globe, space, ocean" | MIT | **Archived** | Skip |
| [ShortGPT](https://github.com/RayVentura/ShortGPT), [Text-To-Video-AI](https://github.com/SamurAIGPT/Text-To-Video-AI) (helper) | Early versions of the same idea | No checking described | MIT | Unclear | Skip |

**Conclusion:** I found no open-source project that really solves matching. Most search with a few words and take what comes. That is a chance for us.

## 3. Checking whether a picture fits

| Name and link | What it does best | What we can take from it | Licence, paid product? | Still maintained? | Use / learn / skip |
|---|---|---|---|---|---|
| [TIFA](https://arxiv.org/abs/2303.11897) (helper) | Turns a text into small questions and lets a model answer them from the picture. Agrees better with people than older scores | **Our main idea:** several yes/no questions instead of one score from 0 to 10 | Paper; we use the idea | Paper, 2023 | Learn |
| [VQAScore](https://arxiv.org/abs/2404.01291) and [code](https://github.com/linzhiqiu/t2v_metrics) (helper) | Asks "does this show ...?" Reported as better than similarity scores, which treat a sentence as a "bag of words" | Why a similarity model may **sort** candidates but must never **approve** one | Code Apache-2.0; model weights not checked | Yes, June 2026 | Learn |
| [Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) (helper) | Finds pictures and video by meaning | Sorting, if we later have thousands of client clips | Apache-2.0, yes. Urdu not confirmed | Yes, 2026 | Later |
| [SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384) (helper) | Smaller model for the same job | Same | Apache-2.0, yes | Published 2025 | Later |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) (helper) | Finds the cuts in a video | Splitting client clips. FFmpeg can do it too; in my trial with FFmpeg soft transitions were missed | BSD-3, yes | Yes, 5 Dec 2026 | Use, for client clips |
| [B-Script](https://arxiv.org/abs/1902.11216) (helper) | Study with 110 people: suggestions for B-roll, learned from experts and tied to the transcript, made more engaging videos | Choose pictures from the words and their time, not from a topic list | Paper | 2019 | Learn |

## 4. Footage libraries

| Name and link | What it does best | Rules that matter for us | Price | Use / learn / skip |
|---|---|---|---|---|
| [Coverr API](https://api.coverr.co/docs/) and [licence](https://coverr.co/license) (me) | **The only free library here that says in plain words that SaaS apps are allowed.** Titles and descriptions, vertical filter, and a mark for AI-made clips | No training **or testing** of AI models with its clips. No competing library. The free key needs one "Videos by Coverr" link in an app, or one credit in each post. Premium clips carry a watermark on the free key. "Sponsored" results have another licence: leave out | Free key, 50 calls an hour. Pro: $24 a month listed, $18 at the current offer; 2,000 calls an hour, no credit needed | **Use** |
| [Pixabay API](https://pixabay.com/api/docs/) (me; [terms](https://pixabay.com/service/terms/) helper) | Large, free, already built in | Commercial use yes. Searches must be cached for 24 hours. "Do not send lots of automated queries"; mass downloads and competing services forbidden. **Not clear for an automated SaaS: ask in writing.** I found no AI mark in the API documentation, although AI-looking clips are in the results | Free | **Use, and ask** |
| [Pexels API](https://www.pexels.com/api/) (me; [terms](https://www.pexels.com/terms-of-service/) helper) | Best search results of the free ones | **No new keys at the moment.** Link to Pexels required. Same unclear points as Pixabay | Free | Use when a key is possible |
| [Storyblocks API](https://www.storyblocks.com/business-solution/api) (helper; me: one search page) | Made for products like ours; names Pictory as a customer; end users may publish on web and social media | Contract needed; film and TV cost extra | **Not public, ask for a quote.** Test keys are free | **Ask now, decide after the tests** |
| [Openverse](https://api.openverse.org/v1/) (already in our code) | Free photos, real places and history | We only accept CC0 and public domain; keep that | Free | Keep, for real places and people |
| Shutterstock | Large | Page refused to open. **Not checked** | Unknown | Open |

## 5. Making pictures and video with AI

| Name and link | Price today | Licence and limits | Use / learn / skip |
|---|---|---|---|
| [Gemini 3.1 Flash Lite Image](https://ai.google.dev/gemini-api/docs/pricing) (me) | $0.034 per picture (1K), $0.050 (2K) | Google claims no ownership of the result; we are responsible for its use | **First choice to test** |
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) (helper) | About $0.01 to $0.02 at [fal](https://fal.ai/models/fal-ai/flux-2/klein/4b) (I read $0.009 per megapixel on a related price line) | **Apache-2.0**; can also run on our own GPU. The 9B version is non-commercial | **Second candidate** |
| [Gemini Omni Flash 1.2](https://ai.google.dev/gemini-api/docs/models/gemini-omni-flash) (me) | About $0.07 per second at 720p (5,792 tokens × $12 per million) | 3 to 15 seconds | Test for short moving shots |
| [Veo 3.1 Lite at fal](https://fal.ai/models/fal-ai/veo3.1/lite/image-to-video) (me) | $0.03 per second at 720p without sound, $0.05 at 1080p | 16:9 and 9:16. **Google closed the Veo 3.1 preview models in its own API on 22 October 2026**, so it may not last | Cheapest candidate, with a spare ready |
| [LTX-2.5](https://fal.ai/ltx-2.5) (helper) | $0.09 per second at 720p | Free below $10 million yearly revenue, and not for products that compete with its maker | Skip |

**All pictures made by AI?** 17 pictures a minute cost about $0.58 before second tries, and all-video costs $1.80 to $4.20 a minute. It also looks artificial and is wrong for news. So real footage first, AI for the gaps.

**YouTube:** realistic AI scenes [must be declared](https://support.google.com/youtube/answer/14328491?hl=en) (me). Our label rule already fits this.

## 6. Commercial products and editors
- [OpusClip](https://www.opus.pro/blog/b-roll-suggestions-api) (me) describes three steps: find phrases that need a picture, then **search the library by meaning or create the clip**, then put it in. That is the same shape as our plan.
- [Invideo](https://info.invideo.io/task/blog/automatic-b-roll-selection-video-script-invideo) (me) claims the same with a paid library, without explaining how it checks.
- Editors' guides agree on simple rules: if the words name something that can be shown, show it; an idea needs a deliberate picture, not a random one; vary the length of shots. I found no strong study behind these rules.

## 7. A deadline
**OpenAI switches off `gpt-4o` on 14 January 2027** ([list](https://developers.openai.com/api/docs/deprecations), me). It plans our shots and judges our pictures. The named replacement, `gpt-6-luna`, [accepts pictures](https://developers.openai.com/api/docs/models/gpt-6-luna.md) and costs $0.10 in and $0.50 out per million tokens. Whether it judges well enough must be tested.

## 8. What I really recommend
1. **Small yes/no questions about the spoken words** (idea from TIFA and VQAScore), asked on real frames of the part we will use.
2. **Pixabay and Coverr together, searched by meaning.** Written permission from Pixabay. A Storyblocks quote now.
3. **AI pictures only for the gaps (the owner decided on 31 December: yes, from test video 3 on):** Gemini Flash Lite Image against FLUX.2 klein 4B.
4. **Two candidates and a judge** also for AI pictures (ViMax).
5. **Client clips:** cut into shots, describe once, search by meaning (VideoAgent).
