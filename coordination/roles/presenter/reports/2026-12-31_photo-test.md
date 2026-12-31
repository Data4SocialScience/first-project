# Photo test: a still photo speaks Urdu (31 December 2026)

Owner's sentence (Presenter chat, 18:27): "Run the test: the photo, at most $2". Both jobs complete. **Never send them again.**

**Film to watch, with sound, 20.6 s, wide:** `E:\content-engine\work\avatar-engine\private\photo-test\WATCH\photo-man-speaks-urdu.mp4` (picture untouched, Amjid's voice put under it). Private test; not published, not for a client.

| Job | Sent | Time at Hugging Face | Real cost | Booked |
|---|---|---|---|---|
| 1. The photo moves (LivePortrait) | 19:10 | 4 min 9 s (expected 7.7 min) | $0.17 by the second, at most $0.21 | $0.67 |
| 2. New lips (TBDub) | 21:20 | 6 min 7 s (expected 7.8 min) | $0.25 by the second, at most $0.30 | $0.67 |
| Together | | 10 min 16 s | $0.43, at most $0.51 | $1.34 |

Program: engine `c95296f`, pipeline `23b767b`. Plans `b917f86e8afe` and `9a0c00073a4b`. An app restart stopped the waiting second job before it was sent; checked in the job folder, at Hugging Face and in the spend record, then sent once.

## What we see (stills, not watched moving, not listened to)
Good:
- Moved clip, measured on all 514 pictures: no dark line at the edge, no picture stands still, no jump, lean in the middle 1 degree, eyes closed in 3 % (blinks). Face whole in every still.
- Lips sharp up to the last second (36 stills of the mouth); the old photo route blurred at 21 s.

Not good:
1. **A very faint rectangle on the plain wall around the head**, from the lips job (about x 670 to 1360, from y 145). Hard to see in a normal picture, clear when the contrast is raised. A plain white wall shows it most.
2. A step of a few pixels on the outline of the shoulder, from the moving job.
3. Teeth change between pictures: sometimes only the lower row, the inside of the mouth very black; in one of 36 stills the round open mouth is blurred inside.
4. Skin and lips a little smoother than in the photo.

Ideas, not built: take only the face from the lips result and the wall and the shoulder from the clip before it. That could be tried free on the kept files.
