# The speaking photo: causes of the owner's three points, and does the animation model have to change? (31 December 2026)

Owner's words: `feedback\2026-12-31_speaking-photo.md`. Everything here was free.

**Answer: no, not now.** The movement and the lips are liked and stay. Two of the three points come mostly from the photo, the third can be repaired free. One limit stays: this animation model moves only the head, never the body. If the next film still looks stiff, one comparison with Wan-Animate-2 is worth its money.

| Owner's point | Cause | Proof | Remedy |
|---|---|---|---|
| Expressionless, robotic | The photo is a passport-like face. The model adds Zeeshan's movement to the face it gets. And the body stands completely still while the head moves | Coat below the shoulder: 0.0 pixels of movement; head: 32 usual, 67 most. Same movement on a smiling photo: friendly face in 7 of 7 pictures | Photo with a light, natural smile. The still body stays |
| Dark mouth, no tongue | Mouth closed in the photo, so the animation model invents grey teeth. The lips model takes teeth from exactly this clip (`ref_video=reference_clip` in its `inference.py`) | Same lips model on Zeeshan's real recording: bright, clean teeth. Smiling photo: white teeth already in the moved pictures | Photo with visible teeth. A tongue is hardly seen for Zeeshan either: that part is the lips model, and we do not know a switch for it |
| Shoulder moves with the head, coat changes colour | The model moves a square around the head and pastes it back; the upper shoulder lies in the square. The lips model then matches the colour of its own square | Collar and upper shoulder: 1 to 2 pixels usual, 7 to 19 most. Colour of the coat near the neck off by 4 to 5 (visible from about 2), further out about 1 | Take only head and neck from the film, coat and shoulders from the photo. Tried, works |

**Films:** `private\photo-test\WATCH\photo-man-still-shoulders.mp4` (repaired, same lips and voice; 28 stills looked at, not watched moving): coat still, true blue, no step on the shoulder. The faint box on the wall is still there, because the cut-out is wider than the head; jaw against collar slightly soft in 1 of 8 close-ups. `private\photo-test-2\smile_7_pictures.mp4`: seven real pictures of the smiling man (`pexels-vincent-santamaria-194760512-37148308.jpg`, an adult), no lips made yet. In some of them the smile looks a little forced while speaking; his photo is upright, so a wide film has blurred sides.

**Lips against sound** (measured on the film): best match at zero shift, fits the owner's "very great".

## Built (1 January 2027)
The program now finds the clothes by itself, without a new model (MediaPipe's person finder, already in use, and OpenCV). Engine PR 11, pipeline PR 163. Of the lips job only the lower face is kept, so the box on the wall is gone too. Film: `private\photo-test\WATCH\photo-man-repaired-by-program.mp4`. Long hair or a hand beside the face: refused, the old clip stays.

## Other animation models (read at the source on 31 December, nothing tried)
| Model | For us | Against |
|---|---|---|
| **Wan-Animate-2** (Alibaba, 7 August 2026), [card](https://huggingface.co/Wan-AI/Wan2.2-Animate-2-14B), [paper](https://arxiv.org/abs/2608.06009) | One photo and one recording: exactly what we have. Copies the whole upper body, so shoulders and coat move naturally. Apache 2.0. In the makers' own blind votes over 70 % prefer it to its predecessor | Draws the whole person new, so the face may change; makers say nothing about teeth, colour drift or long clips. Memory and time not stated, shown on 2 to 8 cards; download about 83 GB |
| Wan2.2-Animate (2025), [paper](https://arxiv.org/html/2509.14055v1) | Better than LivePortrait in its makers' numbers for portraits (94.7 against 118.7, lower is better) | In a study by a competitor people preferred LivePortrait. Older than Wan-Animate-2 |
| LongCat-Video-Avatar 1.6 (Meituan), [card](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) | MIT. Second of all in 33,051 votes, ahead of HeyGen | Invents its own movement and its own lips, so the two things the owner likes would be lost; Urdu not mentioned |

LivePortrait's makers: the stitching only holds the shoulder in place ([paper](https://arxiv.org/html/2407.03168v2)); breaking at the shoulder is a known complaint ([issue 507](https://github.com/KlingAIResearch/LivePortrait/issues/507), only the title read).
Price of a Wan-Animate-2 test: a guess of $1 to $3 for 20 s, once per person, not per video. A real figure needs a free preparation first.

## Proposal, in this order
1. Build the still shoulders into the program (free). Done, waits for the merge.
2. The same test with the smiling photo: two jobs, at most $1.34, really about $0.50. Needs the owner's sentence.
3. Only if that still looks stiff: prepare Wan-Animate-2 and compare both films on a test sheet. The lips step stays the same.
