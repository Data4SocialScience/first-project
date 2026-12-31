# Plan: the clip step clearly faster, with the same strictness

Visuals, 30 December 2026. **The coordinator said yes**, with the turns on `http.py` (only the lock) and `added_up.py`, and four conditions:
1. Platform reads the `http.py` change before its pull request, and says so in it.
2. In doubt booked too high, never too low.
3. The number at once is a setting; 1 is exactly today's way. If the PC or a service gets into trouble, the video is still made, only slower.
4. The tests of the last cent and of a stop in the middle use real threads.

Platform's ten points: `roles\platform\reports\2026-12-30_paid-calls-side-by-side.md`.

## Where the 663 seconds of video 1 went (measured from the saved run)

| Work | Seconds | How many |
|---|---|---|
| Questions to the picture model | 226 | 25 |
| Work on the PC with the big clips: does it move, and pictures for the check | 203 | 27 clips |
| Preview pictures | 105 | 238 |
| Pixabay searches | 55 | 75 |
| Loading the big clips | 54 | 27 clips, 232 MB |
| The rest | 20 | |

Pixabay's limit was never reached (at most 88 calls in a minute, with the previews counted).

## What I would do at the same time
1. **Load** up to 6 files at once: searches and previews of all shots.
2. **Ask** up to 4 questions at once. A group is asked as soon as its previews are there, while the next ones are loading. "What does the clip show" and "does it fit" stay one after the other for the same clips, because the second needs the first.
3. **Prepare** the likely clip of every shot ahead: load it and test its movement, 2 or 3 at once. The same for the pictures for the check.

**The choice itself stays one after the other, in the order of the film, in one place.** It only finds its answers and files ready. So no clip can go to two shots.

## What must not change, and how I prove it
- **Same questions, same choice:** a free replay of video 1 with its saved answers, once the old way and once the new way. The questions, the chosen clips and the report must be the same.
- **No clip in two shots:** tests in which several shots want the same clip and the answers arrive in mixed order.
- **Exact costs:** today a question that is still open counts at its full reserve (1 cent) when another one is booked. That is right when questions come one after the other. With four at once up to 3 cents too much would be booked. I would make it know the questions that are open right now. The check "is there money left?" and the reserve become one step, so that two questions cannot both take the last cent.
- **Pixabay's limits:** one shared count for all searches, as now, and the pause after "too many requests" stops all loading at once.
- **A run that can be continued:** every answer is saved at once under the same key as now, so a finished question is not paid again. One difference: a crash can lose up to 4 open answers instead of 1. Each then counts as "not checked" and stays booked at 1 cent.

## What I need
- **A turn on `src/vp/providers/http.py`.** Today a call and its booking are one piece, and the database allows only one at a time. The booking must be locked and the lock let go only while the call is on its way. No price, limit or approval check changes. Platform should read it.
- A turn on `src/vp/ledger/added_up.py` (written by Visuals) for the open questions.
- The rest is in `pixabay.py`, `settle.py`, `direct.py` and `picture_questions.py`, my own files.

## Order, as small pull requests
1. The lock in `http.py` and the exact costs, with tests. Nothing gets faster yet.
2. Loading and asking at the same time. This brings the most.
3. Preparing the clips ahead.

## Expected time
Measured on 30 December with 12 clips of video 1 (`scripts\side_by_side.py`, PC alone, same results each time):

| Work on the PC | 1 at a time | 2 | 3 | 4 |
|---|---|---|---|---|
| Does the clip move? | 65 s | 48 s | 47 s | 46 s |
| Pictures for the check | 11 s | 10 s | 10 s | 11 s |

So 2 clips at once are enough, and side by side saves only a quarter of this work. More comes from doing it while the model is answering. My first estimate (4.5 to 5.5 minutes) was too hopeful: **now about 5 to 6 minutes instead of 11.** The free replay will show the real time. **Measured after step 2 (30 December): 456 seconds (7.6 minutes) instead of 633.** Step 3 is not begun. Steps 1 (125) and 2 (129) are merged, main `94527fb`.
