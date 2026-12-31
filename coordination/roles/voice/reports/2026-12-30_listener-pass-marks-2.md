# Marks for the second fresh test, fixed before it

30 December 2026, 13:38, Voice lead. The coordinator agreed to a second test. No clip of the new set has been heard. Nothing below changes after the result is known. The listener itself is unchanged: commit `c092bc1`, same limits, same settings.

## How far from the mistake the named word may be
**A fault found by time ("too much sound at ...") counts as found when the named word is inside the repeated passage or at most the second script word before or after it.** One word further is a false alarm.
Faults of the other kinds (skipped, added words) and doubts keep the old rule: the place itself or the word directly beside it.

**Why this is close enough for the repair:** the program never records single words again. It records the whole part again, whole sentences of at most 40 seconds, and the listener hears one part at a time. So whatever word is named, the new recording contains the mistake. The place only helps a person who wants to check.

**Why there is a limit at all:** a fault far from the mistake would show that the listener reacted to something else. It would then do the same on a good part.

**Why two words:** Whisper writes a repeat once and gives its time to a word close behind it. In the first fresh test the distance was 0, 1 or 2 words. The number comes from that test, so only new clips can confirm it.

## The new clips
26 clips, 308 s, one planted mistake each: 7 times two words said twice, 7 times three, 6 times five, 6 times three words skipped. No planted word was planted in an earlier set. 24 clips come from the four recordings used before, because there are no other long ones with a script; 2 come from Amjid's trial, which never had a planted mistake. **So the places are new, most of the voices and sentences are not.**

## Marks (numbers as before)
| Question | Good enough | Weight |
|---|---|---|
| False alarms on the 11 good parts | **0** | must; already heard with these settings: 0 |
| False alarms at other places in the 26 new clips and the 27 first clips | **0** | must |
| Five words said twice | found in at least **5 of 6** | must |
| Three words said twice | found in at least **5 of 7**, at most 1 without even a doubt | must |
| Three words skipped | found in at least **4 of 6**, every one at least a doubt | must |
| Two words said twice; time (at most 3.5 times the length) | only reported | information |

- The 27 first clips are heard only if every other mark is passed. Otherwise they cannot change the result.
- Passed: I open the pull request and recommend the listener for test videos, Urdu only.
- A false alarm: it stays off. Only a "found" mark missed: that rule may only write doubts.
- **The first fresh test stays "not passed".** Its clips are not counted here.

**Judge:** `tools/ears_second.py <tools> judge second`. It measures the distance itself. On the first fresh test with the old distance it gives exactly my count by hand (3 of 7, 2 false alarms). Speaking speed in the judge: 13.5 characters a second, as in real videos (the first judge had 16); on both sets heard so far this changes no result. Fingerprints: `tools/ears/code_of_second_test.txt`.
