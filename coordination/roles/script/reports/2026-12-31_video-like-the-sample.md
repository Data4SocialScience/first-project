# How we see that the next video sounds like the sample

Written on 31 December 2026, before the first sample. Not to be changed afterwards.

**Before the voice is paid.** The script of the video is counted against the text the owner chose:

| What | Must be |
|---|---|
| Speaking style and writing model | the same as in the chosen text |
| Words per sentence, on average | at most 3 more than in the chosen text |
| Longest sentence | at most 24 words |
| Sentences that speak to the viewer | at least half the share of the chosen text |
| Sentences that hide who acts | at most 1 |
| Sentences the program still marks as written | none |

Free, one command (`JOB_FOLDER` is the folder of the video under `runs`; NAME is the chosen text):

```powershell
python like_sample.py E:\content-engine\runs\ear-sample-1\scripts.json NAME JOB_FOLDER
```

It lies in `roles\script\tools\ear\` and runs with the `.venv` of `work\script` and `PYTHONPATH=src`. It does not compare the writing model; read that in the spend file of the job (`text_model`).

**In the finished video.** The voice reads this script word for word, and the program that listens to the voice names places that differ. So the count of the script holds for the video too.

**What a count cannot see:** whether it really sounds like a friend. That stays the owner's judgment. A text can pass every count and still sound wrong.
