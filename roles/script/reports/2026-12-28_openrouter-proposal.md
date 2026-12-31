# Proposal: the script steps through OpenRouter

Script lead, 28 December 2026. Nothing built, nothing spent. Prices read today from OpenRouter's public list.

**Recommendation:** one counted OpenRouter route for all text steps, old and new, with OpenAI writing and another maker checking. Do not build it only for `gpt-4o`: OpenAI switches off `gpt-4o` and `gpt-4o-mini` on [14 January 2027](https://developers.openai.com/api/docs/deprecations). OpenRouter shows no end date; I do not count on that.

| Job | Maker | Model |
|---|---|---|
| Write | OpenAI | `gpt-4o` until it stops, then `gpt-6-luna`, `gpt-6.1-terra` or `gpt-6.2-sol`; the owner chooses after a blind comparison. Luna is by far the cheapest, and OpenAI names it as the replacement |
| Read pages | OpenAI | `gpt-6-luna` (code confirms every quote) |
| Check | Anthropic or Google | `claude-haiku-5.5` or `gemini-3.5-flash-lite`; the planted-error test decides, not I, because I am a Claude model |

**Shared with PR 51:** fixed maker, no fallback, no maker that collects data, price ceiling, booking of the reported cost plus 5.5%, no second sending of a call that may have been paid. These move into one shared file **after Test A**, which runs from a fixed commit.

**Must change:**
1. The new stage must compare the makers, not the word "openrouter" with itself.
2. Search: `gpt-4o` has no search of its own there. Use OpenRouter's Exa search ($0.007 each) with a fixed maximum. We still read the pages ourselves.
3. Hidden thinking is paid as output: set it to "low" and raise the output limit, so each call reserves more.
4. New prices in `estimate.py` (Platform). Its forecast now uses the `gpt-4o-mini` price for any unknown model, which is far too low.
5. `openrouter` as a text provider in `m1_backend.py` and the profile. It is never picked automatically.

**Cost,** calculated with one repair round, search, the old editorial review and the fee; without shot plan and metadata. High = 1,500 thinking tokens per call, my guess.

| Writer | 1 minute | 3 minutes | Per minute, at 3 minutes |
|---|---|---|---|
| `gpt-4o` | 7–10¢ | 15–20¢ | 5–7¢ |
| `gpt-6-luna` | 4–7¢ | 9–14¢ | 3–5¢ |
| `gpt-6.1-terra` | 5–12¢ | 11–20¢ | 4–7¢ |
| `gpt-6.2-sol` | 7–18¢ | 14–28¢ | 5–9¢ |

Every call is booked in whole cents, so the spend record shows more: 15–24¢ and 20–36¢. Script's share is 32¢ and 56¢.

**The old `gpt-4o` steps** (research, fact check, script, editorial review, shot plan, metadata): same model and instructions through the new route until 14 January, at the same price plus 5.5%. After that they all need a new model. Research, editorial review, shot plan and metadata stay in use even with the new stage on.

**Order:** Test A, build with fake replies, one small paid trial call per model, then the planted-error test ($1.00 limit). Run that test on both checkers and on the model that replaces `gpt-4o` in the old check; a test of `gpt-4o` alone is worth 17 days. The runner needs a small addition for the new checker.

**Needs the owner's yes:** OpenRouter for scripts (today's yes covers the picture test only; client facts would pass through one more company), the $1.00 test on this route, and a budget for the blind comparison.

**Not known:** whether the reported cost includes searches (the trial call must show it), Exa's terms, how much the models think, and how good they are in Urdu.
