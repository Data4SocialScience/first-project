# Report: Voice, 28 December 2026

**The wrongly spoken amounts are repaired** in https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/65, now at `4c542b4`, with main `a1c3b84` merged in. No paid call, no download.

## Cause and repair
Number, scale word and currency were read word by word. An amount is now read as one unit: all of it is spoken, or all of it stays as written and is reported.

| Written | Spoken now |
|---|---|
| $30-40 billion | thirty to forty billion dollars |
| Rs. 300-500 crore | three hundred to five hundred crore rupees |
| 2024 rupees, 1999 dollars | two thousand and twenty-four rupees, one thousand nine hundred and ninety-nine dollars |
| 50٪, ٪50, 50 % | fifty percent |
| $2 trillion-plus | stays as written and is reported |

**Relatives that I found and repaired:** "$5 bn", "$ 5 billion", "$500m-$2bn", "$30 to $40 billion", "5 billion USD", "Rs. 500/-", "5 million km", "around 1950 people", "In May 5 million people".
**These stay as written, because they have two readings:** "$30 to 40 billion", "$3 or $4 billion", "5 m", "2022 floods", "in 1999 dollars", "SAR 500".

## Proof
- Your 36 lines: every line is right, or whole and reported. All your cases are in the tests.
- One test combines 8 ways to write the currency, 6 numbers, up to 6 scale words and 10 endings in both languages. It accepts only the exact reading or untouched text. It found three more faults while I worked.
- 62 of the tests for spoken text fail on `59e2cb9`; all 135 pass now.
- 14 test files of my area pass after the merge of main. `test_paid_call_after_crash.py` needed attention: one test hit its 120-second limit while the PC was full. The next run passed that test but ended with an error outside the checks, whose text I did not catch. The third run was clean, 8 of 8. I did not change that code, but watch it in the full suite.

## Your question: what does the forecast count?
**Neither text.** It is the target length times 16 characters a second. The price that is booked for each call counts the spoken text, which is what is billed, so nothing is booked too low.

| Real script | Script | Spoken | Difference | Forecast* | Booked |
|---|---|---|---|---|---|
| 1 | 1,252 | 1,258 | +0.5% | 39 cents | 39 cents |
| 2 | 1,346 | 1,344 | -0.1% | 41 cents | 43 cents |
| 3 | 1,220 | 1,234 | +1.1% | 37 cents | 38 cents |

\* At the real length of the recording. The up to 2 cents more come from rounding up each part.

These three scripts hold at most two figures each. **A text full of figures is different:** a made-up test text grew 1.7 times in Urdu and 2.2 times in English. The forecast would then be too low by that much, while the budget check of every call still uses the true number. The file is no longer mine. If you want it exact, the forecast after the script should count the spoken text.

## Not tested
- The end-to-end tests and the full suite have not run since this repair.
- No real voice call. No Urdu speaker has checked the spoken forms.
