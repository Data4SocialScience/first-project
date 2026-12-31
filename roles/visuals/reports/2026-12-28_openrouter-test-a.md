# Report: Test A through OpenRouter, ready for your go

Visuals lead, 28 December 2026. **Spent: $0.00.** I did not open the key file. [Pull request 51](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/51).

## Done
- **Connection:** only for the picture test, through the counted client, with its own entry in `config/providers.yaml`. Fixed maker, no fallback, `data_collection: deny`, and a price ceiling at the list price. An answer from another model is refused.
- **Booking:** the cost OpenRouter reports, plus 5.5%, rounded up to whole cents for each call. No usable cost: the full reserve stays.
- **Never paid twice:** a call whose answer is lost is not sent again. That round is then "not finished", and its model cannot win. Only a clear refusal, which OpenRouter does not charge, may be sent again.
- **Two rounds and the choosing rule** as you asked. The rule is in `tests/visual_eval/RULE.md`. After the first paid call the script refuses to go on if the rule, questions, limits, labels or pictures change.
- **The report** shows bad clips let through, good clips lost, Urdu apart, answers that changed, real cost, and the cost to check one finished minute (17 shots) once.

## Checked on the official pages, 28 December
| Model | Maker | Per million tokens, in / out | Most tokens per picture | Worst case, both rounds |
|---|---|---|---|---|
| `openai/gpt-6-luna` | OpenAI | $0.10 / $0.50 | 850 | 28 cents |
| `anthropic/claude-haiku-5.5` | Anthropic | $0.10 / $0.50 | 448 | 28 cents |
| `google/gemini-3.5-flash-lite` | Google Vertex, worldwide | $0.30 / $2.50 | 1,120 | 56 cents |
| `openai/gpt-6.1-terra` | OpenAI | $1.00 / $5.00 | 420 | 111 cents |
| **Together** | | | | **223 cents** |

- Gemini is there at the normal price, not only at the EU price.
- All four accept pictures and JSON answers. Thinking counts in the output limit and is paid. All four get the same setting ("low").
- `deny` leaves out makers that collect data. OpenAI and Google may still keep requests for a time to find misuse. Anthropic is not on OpenRouter's list of makers that keep nothing.

## Proof
- Free dry run with the real pictures: 230 cents for everything together. The largest request is 1.8 MB of 8 MB allowed.
- Rehearsal with a fake service, repeated after the merge of main: trial calls and a full run with all four models; and a real crash, where the process was killed while a call was on its way. After the restart nothing was sent twice, and the lost call stayed booked.
- My area's tests pass: 91 for the checker and this test, and the tests on keys and allowed addresses. Type check and lint are clean.

## Added after your answer (28 December)
- **Trial:** its own command, one small call for each model, with three plain colours that are not in the test. It checks the model name, that the pictures arrive, the JSON, the price field, and that cost and input tokens stay within our worst case. The first failure stops the others, and nothing is repeated by itself. Only `--again <model>` sends a failed trial once more.
- **After the trial** the script lets only the connection be repaired. Once round 1 begins, that is closed too.
- **Luna and Haiku always run both rounds.** For a model that did not pass round 1, round 2 counts only for the pair. This is in `RULE.md`.
- **Worst case now: 230 cents** (223 for both rounds, 7 for the trials).

## Not tested
- Any real reply from OpenRouter.
- The full test suite.

## Open
| For | What |
|---|---|
| Coordinator | The go and the day |
| Coordinator | The approval file: provider `openrouter`, 250 cents, valid for some hours. And `OPENROUTER_API_KEY` in the environment of the run |
| Coordinator | The 5.5% fee has a minimum of $0.80. If less than about $14.55 of credit was bought at once, the real fee was higher than we book |

## The trial calls, 28 December, run `test-a-20261228`
All four worked at the first try, from `f683916`. Day's total before: $0.00. After: $0.04, 4 paid calls.

| Model | Tokens in / out | Cost reported | Booked |
|---|---|---|---|
| GPT-6 Luna | 1,273 / 26 | $0.00017205 | 1 cent |
| Claude Haiku 5.5 | 1,441 / 35 | $0.00016160 | 1 cent |
| Gemini 3.5 Flash-Lite | 3,353 / 22 | $0.00106090 | 1 cent |
| GPT-6.1 Terra | 1,273 / 26 | $0.00172050 | 1 cent |

- For Luna and Terra, OpenRouter reported 25% more for the input than the normal input price. This fits OpenAI's price for writing to its cache (1.25 times), which is on OpenRouter's price list. Our worst case did not count it.
- Worked out again with that price: both rounds stay at most 223 cents. With the 4 cents booked, everything is at most 227 of 230 cents.
- The trial proves the connection only. It says nothing about how well a model judges.
