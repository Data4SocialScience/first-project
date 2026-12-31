# Making a run clearly faster: judgement, no work done

Written 30 December 2026 by Platform. Measured from the saved run of test video 1 (30 Dec, 02:41 to 03:06, 25 minutes).

## Where the time went

| Step | Seconds | What I measured |
| --- | --- | --- |
| Clips | 663 | 365 calls, strictly one after the other. Waiting for them adds up to 404 s, and exactly 404 s had a call open: nothing ever overlapped. The other 260 s are work on the PC (taking pictures out of clips) |
| of these: picture model | 224 | 25 questions, about 9 s each |
| of these: Pixabay | 180 | 340 small calls and downloads, half a second each |
| Last look | 102 | 34 calls booked on it; not looked into further |
| Preview film | 70 | |
| Wide film | 261 | |
| Upright film | 255 | begins only when the wide film is finished and checked |
| All checks | 72 | |
| Voice, texts, edit plan | 34 | nothing to gain |

## What I would do, in this order

1. **Clips: do things at the same time (Visuals).** Fetch about 6 files at once, ask about 4 shots at once, take pictures out
   of 2 to 3 clips at once. Same questions, same model, same limits, so the choice stays as strict. **Estimate: 11 minutes become
   4 to 5.** To watch: Pixabay's limit of calls per minute; a clip must not be given to two shots, so the final
   choice between shots stays in one place; the exact picture costs must still be added up one at a time.
2. **Films: measure first, then choose (Editing).** I do not know yet whether the time goes into decoding, enlarging and
   moving the pictures, or packing the film. One free measurement answers it (`pc_turn.py --alone`, about 10 minutes). Then:
   - The graphics chip in this PC (Intel Iris Xe) can pack films. It is usually much quicker, but the
     picture must be compared with today's before we use it. Helps only if packing is the slow part.
   - Making wide and upright side by side helps only if the processor is not already full. Two parts are already made at once,
     so I expect little on this PC.
3. **A stronger computer for the films, when clients come.** This PC has a small laptop processor (i5-1245U). The films are plain
   computing, so a rented machine with many real cores is the only sure way to a large gain, without touching quality.
   It belongs to the later server work, not to now.

**What I would not do:** a quicker, coarser film setting, fewer clips looked at, or no preview. Each costs quality or a check.
For test videos the preview could be made from the finished wide film, but then its checks come after the
long render instead of before it, and only a minute is saved.

**Together:** step 1 alone brings a run from 25 to about 18 or 19 minutes. With the films twice as quick, if the measurement
shows a way, about 14. These are estimates; only the 404 and 260 seconds are measured.
