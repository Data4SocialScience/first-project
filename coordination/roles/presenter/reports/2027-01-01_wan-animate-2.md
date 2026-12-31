# Wan-Animate-2 against LivePortrait: what it is, and the prepared test

1 January 2027, 02:50. Nothing sent, nothing paid. The owner asked for something with more real movement and free for commercial use, and said "Yes, prepare it".

## Why this one
- LivePortrait moves only a square around the head. Wan-Animate-2 makes the whole picture new: head, mouth, shoulders, hands and clothes follow the recording.
- Commercial use is allowed: Apache-2.0 for code and weights, MIT for its CLIP picture encoder. The model page has no separate licence file, only the mark "apache-2.0"; the makers have not answered a question there about the two helper parts. The parts' own pages say Apache-2.0 (`google/umt5-xxl`) and MIT (`laion/CLIP-ViT-H-14-frozen-xlm-roberta...`).

## What is built (engine branch `feat/wan-animate-2`)
- Quick version (10 steps) through the official library `diffusers` 0.44.0, on one RTX PRO 6000 (96 GB, $2.75 an hour): model and memory fit together, so nothing is moved to and fro as on an A100.
- `same-place`: brings the recording to the framing of the photo. With Zeeshan's recording the face lies exactly as in the photo, and his hands come into the picture.
- After every piece (81 pictures) the job looks at the clock. If the time would not be enough it stops and `fetch` brings what is there.

## Checked free on this PC
- All 2,258 names and shapes in the real model files fit the library (read from the tables of contents only, no weights).
- The whole job program with a tiny random model: photo and recording in, film out, 1080x1920, right number of pictures; also the stop by the clock.
- All packages exist ready-made; the code archive unpacks; price, login and storage read.
- **Two faults found that would have cost the paid run:** transformers 5 leaves the word table of the text part empty (zeros) without an error; and the compiling step needs a C compiler, which our usual small image does not have.

## Not known yet
- Speed and memory on the real card are calculated: about 20 minutes, about 80 of 96 GB. Compiling on a GPU could not be tried here.
- How it looks. Other users report that face and colours can drift away from the photo in longer films. The test is 9.6 seconds, three pieces, so a first look at that too.
- 544x960 is enlarged to full HD, so it may look softer than LivePortrait.
