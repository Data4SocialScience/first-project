# What makes a film attractive and holds the viewer

Editing lead, 1 January 2027, after the owner's question. Builds on `RESEARCH_editing.md` (26 December: tools and papers). A list to choose from, not an order. "Free" = no cost per film; the building time is extra.

**How sure is this?** I found no solid public study that shows which transition or effect makes people watch longer on YouTube. Most numbers on the web are opinions of bloggers. Better proven, for learning from films: pointing at the important thing helps, and decoration without meaning harms (Mayer and later reviews). So: every effect must carry meaning, and the owner's eye decides.

**Test video 2, measured:** 18 plain cuts, no other transition, no music, no sound effect, 2 large texts.

| Group | Element | Today | Cost | Worth |
|---|---|---|---|---|
| Opening | A planned visual surprise in the first 3 seconds | Large opening text only | Free | **Very high** |
| Opening | Best picture of the film first, then the question | No | Free | High |
| Sound | Music that fits the mood, lower under the voice | Built in part, no music source | Licence, owner decides | **Very high** |
| Sound | Small sounds on texts, numbers and chapter changes | No | Free (Kenney, CC0) | **High** |
| Sound | Short silence before an important sentence | No | Free | Medium |
| Transitions | Plain cut | Yes | - | Stays the main one |
| Transitions | Soft fade | Yes, rarely | - | For calm moments |
| Transitions | Chapter change: one strong move (slide, push, paper, light) for each new point | No | Free | **High**, for "five ways" above all |
| Transitions | Fast swing (whip) with a sound | No | Free | Medium, a few times only |
| Transitions | Same shape or movement in both pictures (match cut) | No | Free, needs Visuals | Medium, hard |
| Explaining | Number card for each point: 1 of 5, 2 of 5 | Chapter design exists, nothing chooses it; a number card only when the shot plan asks for one | Free | **Very high** for this topic |
| Explaining | Numbers that count up, simple moving charts | No | Free | **High** |
| Explaining | Circle, arrow or marker drawn on the important thing | No | Free, needs the place from the picture check | **High** |
| Explaining | Page of a source with the key sentence marked | No | Free, rights to be checked | High, also builds trust |
| Explaining | Moving map to a place | No | Free with open map data, licence line needed | High for some topics |
| Movement | Slow move in still pictures | Yes | - | Stays |
| Movement | Depth: person moves in front of the background | No | Free, slow on this PC, not tried | High for AI-made pictures |
| Movement | Step closer on a strong word | Yes, off in the calm style | - | Few times |
| Movement | Speed change inside a shot | Renderer can, never chosen | Free | Medium |
| Layout | Two or three pictures side by side | Yes, repair on its way | - | Stays |
| Layout | Cut-out person on a coloured or paper background | No | Free, not tried | High, a look of its own |
| Look | One colour mood for the whole film (warm, cinema, fresh) | One very light treatment, the same for every film; `soft_neutral` and `punchy` stand in two styles but the renderer ignores them | Free | **High** (owner, 1 Jan): pictures from many sources then belong together |
| Look | A special look for one moment: vintage or black and white for "in the past", with grain and dark edges | No | Free | **High** (owner, 1 Jan), only where it means something |
| Look | Frames: paper photo, rounded window, cinema bars | No | Free | **High** (owner, 1 Jan), a few times per film |
| Holding on | A question early, answered late | Script | - | With Script |
| Holding on | A look back or a small promise in the middle | No | Free | With Script |
| Ending | A last picture that closes the first one | Calm end only | Free | Medium |

**Colours and frames, tried on three pictures of test video 2:** `roles/editing/reports/2027-01-01_colour_looks/colour_looks_and_frames.jpg` (script `roles/editing/scripts/colour_looks.py`). To solve when building: skin must stay natural (vintage makes it dark and reddish), white pictures turn yellow in the warm look, subtitles are drawn after the colours and stay as they are, cinema bars must not take the place of the subtitles, the upright film needs its own frames.

**Tools found**
- FFmpeg here has 58 ready transitions; the program knows 4 besides the cut and the news style allows only the soft fade. More need no new tool.
- [xfade-easing](https://github.com/scriptituk/xfade-easing) (MIT): natural movement for them. [gl-transitions](https://github.com/gl-transitions/gl-transitions) (MIT, two BSD): a large collection of looks.
- [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0): designs for counters, charts, text, chapter changes. We already draw text in the same way (a browser page made into pictures).
- [DepthFlow](https://github.com/lloydjf/DepthFlow): depth in still pictures. Found by search only; licence, speed and source not checked.

**Not done:** no strong channel was studied picture by picture. The "Vox" and Johnny Harris style (maps, marked papers, cut-outs) is known to me from articles only.
**My order:** 1. number cards and chapter changes with small sounds. 2. planned opening. Beside it, because small: one colour mood per film and the frames. 3. counting numbers, charts, circle and marker. 4. music, when the licence is decided. 5. depth and cut-outs, after a try.
