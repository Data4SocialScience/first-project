# The voice of test video 1

30 December 2026, Voice lead. Run `runs/test-video-1/20261229-012433`, only read. Nothing spent, no code changed. Everything here is measured in the files; **nobody has listened**: I cannot hear, and the listener is off.

**Result: technically clean and in time with the captions. The planned speed stays 13.5. Whether every word is said right, and whether it is pleasant, needs an ear.**

| Question | Measured | Judgment |
|---|---|---|
| Speaking speed | 761 characters in 58.02 s = **13.12 a second** (planned 13.5; asked 60 s) | inside my range of 12.9 to 14.3, no change, no pull request |
| Word times | 155 of 155 words, right order, none without length; after all 11 pauses the next word starts within 0.06 s of the sound | good |
| Captions | all 26 start and end exactly with their words; voice and picture not shifted (0 ms) in the wide and the upright video | times are good |
| Caption breaks | 6 of 26 hold the end of one sentence and the start of the next | fault, already known, Editing |
| Pauses between sentences | 0.44, 0.49, 0.20, 0.45, 0.28, 0.38, 0.29 s | fine; the 0.20 s at 19.7 s is short |
| Two voice parts, joined at 26.6 s | same pitch and loudness, no click; the second is about 6% faster | not a fault |
| Loudness | voice file -19.1, finished video -14.9 LUFS (target -14, allowed 2 either way), highest peak -2.9 dB, no distortion | good |
| Pauses | clean, no hiss | good |
| Retakes | none | good |
| Numbers | **the script has none** | not tested by this video |

**Good enough for a client?** By the measurements yes, with two things to improve:
1. **The end is abrupt.** The last word ends at 57.9 s and the video at 58.03 s. About 0.5 to 1 s more picture would help; the check allows up to 1 s. This belongs to Editing.
2. **The sound stops at 12,000 Hz**, because we order it at 24,000 samples a second. The voice has sound right up to that limit, so something is cut off. It is clear, but a higher quality would sound a little brighter. ElevenLabs offers higher qualities; which of them our plan includes is not checked. A change makes old recordings unusable for new runs (new key), so it should be one planned step, not a quick repair.

One channel (mono) is no fault: it plays on both sides. Stereo matters only when music comes.

**Words worth hearing** (seconds in the video): معیشت 20.2, سنبھالنے 23.0, اشرافیہ 29.9, ٹیکنالوجی 31.0, ڈیجیٹل 37.6, ڈھانچے 39.5, درپیش 41.2, الگورتھم 43.9, ارتکاز 46.8, نابرابریوں 49.5, کن 56.7.

**Not checked:** pronunciation, missing or wrong words, tone.

**Question for the owner:** please listen once to these places and name every word that sounds wrong.
