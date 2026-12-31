# The script of test video 3, read by the Script lead

1 January 2027. Job `E:\content-engine\runs\test-video-3\20270101-020745`, read only. Everything here was free.

## The three points
| Point | Result |
|---|---|
| Five really different ways? | Yes: writing, translation and typing, graphic design, video editing, virtual assistant. |
| Nothing that sounds like a promise of income? | Yes. No amount, no "you will earn". |
| One thread to the end? | Yes. The checking model marked nothing, twice. The opening ("only design?") is thin: hardly anybody thinks that. |

## Beside text C (`like_sample.py`, name `teacher_cheap`)
| | C | Video 3 |
|---|---|---|
| Words a sentence | 16.8 | 15.7 |
| Longest sentence | 21 | 20 |
| Sentences to the viewer | 12% | 58% |
| Sentences that hide who acts | 0 | 1 |
| Sentences still marked | 3 | 5 |

Five of the six limits are met. "No marked sentence" is not, and C does not meet it either.

## Fault 1: a refused sentence was kept without a word (repaired, PR 166)
- Sentence 3 says "سی وی لکھ سکتے ہیں". The page only names a proofread CV. The first fact check passed it, the second refused it, rightly.
- The code then dropped all five better sentences, which the check had accepted, and kept sentence 3 as "supported".
- Proof: `tools\replay_video3.py` runs the saved replies through the code. Old code: exactly the waiting text. Repaired code: five better sentences, sentence 3 repaired, nothing marked. The repair, its check and the last listening are stand-ins.

## Weakness 2: no person in it (not repaired)
- The notes held real people: Laiba (web design, her own company; on some days no work at all) and Zahid (a short course in graphic design, then a job), both from BBC Urdu. The writer used neither.
- Likely cause, not proven: my instruction for a promised number asks for the same two things about each way, what one does and what it needs. That makes a list.
- Idea: where a note tells of a real person for one of the ways, tell that way through the person. Laiba's income must not sound like a promise.

## Weakness 3: every fact comes from one page (not repaired)
- The rule "facts from at least two pages" counts the notes that were collected, not the ones the script uses. Six notes came from other pages or people; the script used only the five from one blog.
- The same blog says that nobody can guarantee an income and that the first payment can take weeks or months. The script leaves this out.

## Small
- The better sentence 6 says "لکھ سکتے ہو", the rest speaks to the viewer as "آپ". Nothing looks for that yet.

## Next
Weaknesses 2 and 3 after the owner has seen the video, together with the owner's words. Whether a new instruction works shows only in a paid trial, which needs the owner's own sentence.
