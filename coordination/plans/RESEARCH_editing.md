# Research: editing

Editing lead, 26 December 2026. Every link below was opened on that day (GitHub projects: README and licence through GitHub; papers: abstract only). Nothing from an unknown repository was installed or run. The plan is in `PLAN_editing.md`.

## 1. What I measured here

| What | Result | How |
|---|---|---|
| Rhythm of the December videos | Three videos on three topics (`da6671ebd847`, `17dc9cdef434`, `13cd3534832d`) have their first five cuts within 0.7 s of each other: about 5.1, 8.7, 11.3, 15.7 and 18.8 s. The fourth (`1cda155ea853`) is about 1 s earlier. Average shot in all four: 3.6 to 4.1 s | FFmpeg scene detection on 4 downloaded videos; soft dissolves can be missed |
| Why they are so alike | `visual_story.py` forces wide, medium, close in every beat. A wide shot must last at least 4 s, a medium 3 s, a close 2 s. In `fast_explainer` a wide shot is always exactly 4.0 s. **Fast cutting is impossible today, whatever the style says** | Ran `shot_bounds` |
| Client clip at 1:34 | **It is placed at 0:00.** The edit check allows 1 s of difference, so it would then reject the video | Ran the real compiler; asked for 94.0 s, got 0.0 s (`edit_adapters.py`, `_find_insert_anchor_scene`) |
| Things the plan format has but the renderer ignores | On-screen graphics, zoom/move keyframes, speed, freeze frames, audio crossfades, split screen. Sound effects are made but never placed. Emphasis points are always empty | Read `renderer.py` and `edit_adapters.py` |
| Music | No real source. The "ducking" is one fixed lower volume, not a reaction to the voice | Same |
| Urdu word highlight, today's method (libass) | Letters join correctly and the highlight runs right to left | Rendered and looked at 3 fonts |
| Urdu 9:16 | **A complete 83 s Urdu 9:16 video from 25 October is in the archive** (`archive\vp_run\objects\tenant_default\art_0ebdea12a693.mp4`), with correct captions. So Urdu captions do work in vertical video; the look is plain and the caption sits in the middle of the picture | Looked at 12 frames |
| Bold Urdu text in HTML | Correct Nastaliq, word-by-word entrance, moving red highlight box, over real footage | Own 40-line script with the Chrome on this PC. 115 ms per 1080x1920 frame, one process |
| Five windows with eased entrances | Works in plain FFmpeg. 6 s of 1080p took 14 s to render on this PC | Own filter graph |
| Raw material for free tests | 124 video files, more than 100 of them source clips (720p to 4K), and 3 Urdu narrations (77 to 83 s) | `archive\vp_run\objects\tenant_default` |

Pictures and scripts: `roles\editing\proof\`.

## 2. Projects and tools

| Name and link | What it does best | What we can take | Licence; allowed in a paid product? | Maintained? | Choice |
|---|---|---|---|---|---|
| [FFmpeg](https://ffmpeg.org) (in use) | Cutting, layouts, audio, encoding | Stays the main renderer | Our build is GPL; fine on our own server, not for handing out the program | Yes | **Use** |
| [libass](https://github.com/libass/libass) (in use) | Fast captions, correct Urdu | Stays as the simple fallback for captions | ISC, yes | Yes | **Use** |
| [Playwright for Python](https://github.com/microsoft/playwright-python) | Controls a headless Chrome | Turns our own HTML text designs into transparent pictures | Apache-2.0, yes | Yes | **Use** |
| [HyperFrames](https://github.com/heygen-com/hyperframes) (HeyGen) | HTML to video, frame-exact. About 450 ready blocks: captions, kinetic text, lists, counters, transitions. Has a check that warns when Arabic-type letters are split | Its rule "every frame depends only on its number", block designs, the joined-letters check | Apache-2.0, yes. Many blocks use GSAP, see below; some sample fonts in the repository are commercial | Very active: version 0.10.75, several releases a day | **Learn from it, copy single designs.** Not as a dependency yet: very large and changes daily |
| [GSAP](https://gsap.com/community/standard-license/) | Animation in the browser | Nothing | Free, but not for tools that let users build animations without code in competition with Webflow. Unclear for us | Yes | **Skip**; browser animation or [anime.js](https://github.com/juliangarnier/anime) (MIT) is enough |
| [Remotion](https://www.remotion.dev/docs/license/pricing) | Video in React, very mature | Ideas for caption design | Own licence: free up to 3 people, then $0.01 per render, at least $100 a month | Yes | Skip: cost and a second language with no gain over HTML |
| [xfade-easing](https://github.com/scriptituk/xfade-easing) | Smooth, natural movement for FFmpeg transitions, without a special build | Easing formulas for slides, zooms, windows | MIT, yes | Yes | **Use** (few formulas) |
| [gl-transitions](https://github.com/gl-transitions/gl-transitions) | Large transition collection | Two or three looks at most | MIT, two under BSD | Yes | Learn; good editors mostly use hard cuts |
| [Editly](https://github.com/mifi/editly) | Video from a simple description | How layouts are described | MIT, yes | Last change May 2025 | Learn |
| [pycaps](https://github.com/francozanardi/pycaps) | Captions styled with CSS, states such as "word being spoken" | The state idea for our caption styles | MIT, yes | Alpha | Learn |
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | Topic to short video, most popular (150k stars) | Proof that stock, voice and captions alone look generic; same weakness as ours | MIT, yes | Yes | Learn |
| [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | Agent-made videos with self-review of the final file | Idea: check the finished file, log every choice | AGPL-3.0: no code in our product | Yes | Ideas only |
| [FireRed-OpenStoryline](https://github.com/FireRedTeam/FireRed-OpenStoryline) | Saves an editing style as a reusable "skill"; music by mood; beat cuts | Styles as reusable recipes | Apache-2.0, yes | Last change July 2026 | Learn |
| [CutCraft](https://github.com/chang416/cutcraft) | Refuses assets without a source; one clear final file | Confirms our approach | MIT, yes | Yes | Learn |
| [EVA Video Style](https://github.com/RoverEva/eva-video-style) | 200 looks for talking-head videos | Layout ideas for presenter plus graphics | MIT for the project; check each asset | Yes | Learn |
| [auto-editor](https://github.com/WyattBlue/auto-editor) | Cuts silence | For client recordings later | Unlicense, yes | Yes | Later |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Finds cuts in a file | Measures the rhythm of finished videos; FFmpeg can do it too | BSD-3, yes | Yes | Optional |
| [beat_this](https://github.com/CPJKU/beat_this) | Finds beats in music | Only if the music source gives no beats | MIT code; weights to be checked | Yes | Fallback |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Finds faces | Keep text off faces; Presenter proposes it too | Apache-2.0, yes | Yes | **Use**, shared |

## 3. Papers: how much freedom should the AI get?

| Paper | Finding | What we take |
|---|---|---|
| [AgenticVBench](https://arxiv.org/abs/2605.27705) | 100 real editing tasks from professionals; the best AI agent barely passes 30% | **Do not let an AI edit freely** |
| [Cassette-Editor](https://arxiv.org/abs/2610.37690) | The AI proposes, fixed code works out the consequences and checks rules: 92 of 93 correct in its authors' own test, against 48 of 93 for simple tools | **Our design: AI chooses, code builds and checks** |
| [EditDuet](https://arxiv.org/abs/2509.10761) | An editor plus a critic beats earlier systems in a user study; also tests an AI judge against people | One critic pass on the finished picture |
| [CutClaw](https://arxiv.org/abs/2603.29664) | Places scene changes on changes in the music | Section changes and montage on the beat |
| [VideoAgent](https://arxiv.org/abs/2606.23327) | Many small tools behind one planner; rated close to human work by its own authors | Small, well-defined building blocks |

**On speed:** a study in [Scientific Reports](https://www.nature.com/articles/srep43267) found that viewers blink less with a fast (2.4 s) than with a slower (5.9 s) edit. That points to more attention, but it does not prove longer watching on YouTube. I found no solid public study on that; numbers on creator blogs are opinions. So speed should vary with the content, and the owner's score decides.

**YouTube** does not pay for ["mass-produced, generic, repetitive"](https://support.google.com/youtube/answer/1311392) videos. Identical rhythm in every video is therefore also a money risk.

## 4. Music and sound

| Source | What it offers | Licence for our product | Price | Choice |
|---|---|---|---|---|
| [Epidemic Sound API](https://developers.epidemicsound.com/) | 55,000 tracks, 250,000 effects, search in plain words, beats and best parts, fit to length | **Scale plan names "AI video tools" and covers our clients** (people and firms under $25 million turnover; no ad agencies). Up to 500 YouTube videos a month protected against claims. **But the general [API terms](https://developers.epidemicsound.com/policy/terms/conditions/) say end users have personal, non-commercial use only, unless agreed in writing.** The free plan is for tests only; nothing made with it may be published | Free test key; $99 a month at launch, 500 tracks | **First choice, after a written answer** |
| [ElevenLabs Music](https://elevenlabs.io/music-terms) | Makes a new track per video | Commercial online use allowed. Plans up to Pro are "for individual use only"; Scale is for firms under 10 employees. **A shared music library is forbidden**, so every video needs its own track | [$0.15 a minute](https://elevenlabs.io/pricing/api); Scale plan $299 a month | **Second choice** |
| [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) | Open music model, own GPU | MIT. The authors themselves warn of accidental similarity to existing songs | GPU time only | Fallback, not tested |
| [Pixabay](https://pixabay.com/service/license-summary/) | Free music on the website | Commercial use allowed, not standalone. The [API page](https://pixabay.com/api/docs/) forbids systematic mass downloads and I found no music search there | Free | Skip for automation |
| [Stable Audio Open](https://huggingface.co/stabilityai/stable-audio-open-1.0), [MusicGen](https://huggingface.co/facebook/musicgen-large) | Open models | Special community licence / non-commercial | - | Skip |
| [Kenney interface sounds](https://kenney.nl/assets/interface-sounds) | 100 short sounds | CC0, yes | Free | **Use** for a small fixed effects kit |

## 5. What I really recommend
1. The AI chooses from a fixed menu of proven editing recipes; our code builds and checks.
2. FFmpeg stays. A small HTML text layer is added for bold text and captions.
3. HyperFrames as the design source, not as a dependency.
4. Epidemic Sound for music if the licence is confirmed in writing, otherwise ElevenLabs Music.
5. Measure the finished file, not the plan.

**Not checked:** how anything sounds; commercial editors such as OpusClip, Submagic and InVideo only through search results, mostly written by competitors, so I drew no conclusion from them; strong YouTube channels were not analysed frame by frame. The owner's example videos should fill that last gap.
