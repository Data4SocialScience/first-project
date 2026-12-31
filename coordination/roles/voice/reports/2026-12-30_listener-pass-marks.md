# Pass marks for the listener, fixed before the fresh test

Written 30 December 2026, 10:32 (PC clock), Voice lead, on the coordinator's request. No clip of the fresh set had been heard at this time. The marks and the limits in `listen.py` are **not changed after the result is known**.

**Fresh set:** 26 clips (299 s) with one planted mistake each, in new places: 7 times two words said twice, 7 times three words, 6 times five words, 6 times three words skipped. Same recordings as before, because there are no others with a script.

"Found" means a fault that names the planted place or a word directly beside it. A fault anywhere else is a false alarm.

| Question | Good enough | Weight |
|---|---|---|
| False alarms on the 11 good parts, with the final settings | **0** | must |
| False alarms at other places in the 26 fresh and the 27 first clips | **0** | must |
| Five words said twice | found in at least **5 of 6** | must |
| Three words said twice | found in at least **5 of 7**, and at most 1 without even a doubt | must |
| Three words skipped | found in at least **4 of 6**, and every one at least a doubt | must |
| Two words said twice | no mark, only reported | information |
| Time | at most 3.5 times the length of the speech | information |

**What the numbers decide**
- All "must" lines passed: I open the pull request and recommend switching it on for test videos, for Urdu only.
- A false alarm: it stays off. A false alarm pays for a second recording and can stop a good video, so it weighs more than a missed mistake.
- Only a mark for found mistakes missed: that rule may only write doubts, and I say so. No new limit is tried on the same clips and then called proven; a new limit needs another fresh set.

**Choice of settings, also fixed now:** the fastest of the tried settings that, on the three speed clips, understands at most 1 percentage point less of the text than today's setting on each clip, and still shows the planted repeat as a fault. If none does, today's setting stays. With another setting the 11 good parts and the 27 first clips are heard again.

**What even a pass does not prove:** at most about 1 false alarm in 4 good parts is ruled out by 11 parts without one. English is not measured. Wrong pronunciation is not judged.
