# What the answers mean

Written by the Script lead on 30 December 2026, before the sheet was sent. Not to be changed after the answers.
Ten pairs of Urdu sentences: one stiff, one spoken, mixed as A and B; `key.json` says which is which. It must not go to the owner before the answers are in.
What it decides: which sentences the program gets as examples of how our videos speak (`LANGUAGE["ur"]` in `src/vp/scripting/prompts.py`, the new way of writing, switched off).

**For each pair**

| Answer | What we do |
|---|---|
| The spoken one is chosen, and both say the same | The pair goes in as an example. |
| The owner writes a better sentence | The owner's sentence goes in instead, unchanged, if it keeps the fact. If not, we ask. |
| The spoken one is chosen, but they do not say the same | Not in, until the meaning is repaired and the owner has read it again. |
| "Both are fine" | Not in: it shows the program no difference. |
| The stiff one is chosen, or "Neither is good" | Not in. |

**All ten together** (counted: spoken one chosen and same meaning, or the owner's own sentence)

| Result | What we do |
|---|---|
| **7 or more** | The approved ones go in as a small pull request. Then the paid comparison is ready to be asked for (at most $1.00, only after "run the test"). |
| **4 to 6** | The approved ones go in. New pairs for the points that failed, in a second short sheet. No paid comparison before that. |
| **3 or fewer** | None goes in. My feeling for spoken Urdu is then wrong, and we need sentences from people who speak it, not from an AI. |
| "They do not say the same" in **3 or more** pairs | Speaking simply costs us facts. Then the last look over the script must compare the meaning more strictly before anything is switched on. |

**The two questions at the end**

| Answer | What we do |
|---|---|
| Our videos speak like a friend | The instruction stays as it is ("the way an educated person talks to a friend"). |
| Like a good teacher / like a news reader | The instruction is changed to that. For the news reader, the ten pairs are also looked at again. |
| English words: as people really say them | The instruction stays as it is. |
| Only when there is no common Urdu word / as few as possible | The instruction is changed to that. |

**Limits**
- One reader, ten sentences, read and not heard. It shows what the owner likes, not what all viewers like.
- A speaker will notice which sentence is the stiff one. The mixing only prevents "always B".
- An AI wrote all sentences. The facts are examples and not checked.
- Changed before sending, after the owner's remarks on the AI sheet (rare words, translated expressions): the spoken sentences of 1, 6 and 9, and the whole pair 8.
- It does not show that the program will write like this. Only the paid comparison shows that.

**The meaning in English, for whoever checks the sheet without Urdu** (not in the sheet, because it would help with the question about the meaning)

1. Work is being done so that people in the city get water properly.
2. Farmers in the country earn less because it rained less.
3. Always check the air in the tyres before driving. It can also save petrol.
4. Many people go to sleep late and are therefore tired all day.
5. Do not tell anyone your password.
6. A study found that walking 30 minutes a day may lower the risk of heart disease.
7. Why does water stay cool in a clay pot? (The stiff one: in this video we will examine the reasons.)
8. The program learned from old applications and then began to give women's applications lower marks.
9. Shopping online saves time, but one can also be cheated.
10. Use electricity with thought.
