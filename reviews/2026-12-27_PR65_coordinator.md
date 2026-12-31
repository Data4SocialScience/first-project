# PR 65: numbers written out, voice in parts (coordinator, 27 December 2026)

Branch `feat/voice-spoken-text-and-parts`, `59e2cb9`. Checked merged with main `a1c3b84`; merges cleanly.

**Verdict: good work, the paid part has no fault that I can find; small repair needed in how some amounts are read.**

## Paid part, read in full
- One key per part and take, so a restart pays nothing twice. At most one retake per part, and every retake passes the budget check.
- A script that was sent whole before is found under its old key, also when its outcome is unknown.
- Voice's 112 tests in this area pass on the new main.

## Read wrongly (probe `probe_spoken_PR65_2026-12-27.py`, 36 lines in English and Urdu)
| Written | Spoken now |
|---|---|
| $30-40 billion | "thirty to forty dollars billion" (Urdu the same) |
| $2 trillion-plus | "two dollars trillion-plus" |
| Rs. 300-500 crore | "Rs. 300-500 crore rupees", the currency twice |
| 2024 rupees, 1999 dollars | read as a year |
| ۵۰٪ (Urdu percent sign) | left as written; only "%" is known |

The other lines are right or are left as written and reported, as intended.

## Not checked
- The full suite: after Editing's run.
- How a join sounds, and whether the Urdu forms sound natural: needs a real voice and a native listener.
