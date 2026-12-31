# Report: Voice, 27 December 2026 (second report)

**Result 2 is built as far as it goes without a new model:** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/65 (branch `feat/voice-spoken-text-and-parts`, on top of pull request 55, which is unchanged at `0466cbb`). No paid call, no download, no change in `pipeline.py`.

## Done
| Part | What it does |
|---|---|
| **Text preparation** | Numbers, dates, money, times, units and short forms are written out for the voice by fixed rules, in Urdu and English. "$1.2 billion" is spoken as "one point two billion dollars" |
| **Captions unchanged** | Captions and word times keep the script's own words. The number cards need this: they look for "1.2" in the word times |
| **Nothing is guessed** | What has two readings ("3-1", "24/7", a phone number) stays as written and is listed in the word-time file |
| **Parts** | At most 40 seconds, whole sentences, if possible cut where a segment ends |
| **One retake** | A part that is silent, cut off, distorted, far too fast or slow, or has a silence over 2.5 s is made once more, never twice. If it fails again, the run stops and names the part and the fault |
| **Joining** | One loudness and a natural pause of 0.45 s. Needed: the three real narrations I measured end with their last word, without any silence |
| **For Editing and Visuals** | The word-time file now also lists sentences (start, end, segment), real pauses and parts. Described in `docs/VOICE.md` |

## Never paid twice
- After a restart, all parts are reused, a retake included.
- After a change in one sentence, parts whose words stayed the same are reused.
- **A script that was sent as a whole before this change is found under its old key and reused.** If its outcome is unknown, it is not sent again in parts.

## Proof
- 92 new tests pass. They use the real payment record, with a restart, a faulty first take and an old recording.
- The existing tests for voice, spending, stored calls, presenter and the end-to-end runs pass (about 40 files), one of them only after its fake voice was corrected, see below.
- On the texts of the three real scripts, every cut falls at the end of a sentence (parts of 20 to 33 seconds).
- Every whole number from 0 to 11,999 and some large ones are turned into words and read back to the same number, in both languages. The Urdu words come from the Unicode list, not from memory.
- The fault check on three real narrations: no false alarm.
- **Changed existing tests:** four files used silence as their fake voice, which is now refused; they use a tone. One end-to-end fake answered every call with 150 seconds of sound; it now answers with the length of its own part. No check was loosened.

## Not tested
- The full suite has not run with this branch. It needs a turn from you.
- No real voice call, and nobody has listened. **How a join between two real parts sounds is therefore open.** It should be part of the first real run or the later listening test.
- An Urdu speaker has not checked the spoken forms, for example years ("انیس سو سینتالیس") and "2:30" ("ڈھائی بجے").

## Good to know
- A retake costs a second time for that part (at most about 20 cents at today's cautious price). The forecast does not include it. Every retake passes the budget check first.
- A wrong or missing single word is **not** found. That needs the listener.

## Open
1. **Owner:** the three free models (4.7 GB). The listener and our own word times wait for them.
2. **Coordinator:** a turn for the full suite. Merge 55 first.
3. **Script:** numbers may stay as digits in the script. The script length counts "1.2" as three characters, although it is spoken as three words; with many figures the video gets a little longer.
