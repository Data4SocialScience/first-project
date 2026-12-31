# Several paid calls at once: what the change must keep

Platform, 30 December 2026, for Visuals. Read: main `7158c76`, `providers/http.py` (`request`, `_record_spend`),
`ledger/added_up.py`, and `roles/visuals/PLAN_faster-clips.md`. **The plan is right: lock the booking, let go only while the call is on
its way.** These points decide whether it is safe. I read the change before its pull request.

## Where the lock must be

1. **First part, one piece under one lock:** from the search for earlier entries of the key, over `committed_for_job`, the comparison
   with the run's limit, `estimate`, `reserve` and `submit`, to the `commit` that saves SUBMITTED. If the limit is checked outside
   the lock, two calls take the last cent. Your "is there money left?" (`money_left`) is only a hint; the check in here decides.
2. **Let go only around `client.request`** with its redirects.
3. **Last part, again one piece under the same lock:** every way out, also the timeout (`mark_unknown`), the answer that is too big, the
   refusal (`fail`) and the settling with `added_up.book`, each up to its `commit`, then `_record_spend`, the saved answer and the two
   dictionaries in memory. `_record_spend` reads the spend file, adds and writes it back: without the lock one amount is lost,
   and its `except: pass` would hide that.
4. **One lock for each job's database session, not one for each client.** Every question makes its own `ProviderHTTPClient`, and all of them share one
   session. A lock in the client protects nothing.
5. **Free calls too** (searches, previews): they write through the same session. And everything else that uses this session while threads are at work: a
   `rollback` or `commit` by one side takes the half-finished work of the other with it. Simplest: while questions are
   open, the main thread touches the database only under the same lock.

## What is easily missed

6. **The step's name gets lost in threads.** `current_text_stage` is a context variable, and a new thread starts without it. The cents
   would be booked under no step ("unassigned"), and the cost table would show the clip step as free. Start every thread with
   `contextvars.copy_context().run(...)`.
7. **When one question ends the run** (no credit, limit reached, kill switch): start no new ones, but wait for those on their way
   and book them. An abandoned one stays SUBMITTED, counts at its full reserve and is refused on the next start.
8. **The same key twice at the same time** ends with "outcome is unknown". Take equal questions together before asking.
9. **`added_up`: leaving the open questions out is right,** because each still holds its own reserve in the shared record. But "open right now" must mean:
   sent by this program and not yet booked. One left over from a program that crashed must go on counting at its full reserve,
   as today. Take a question off the open list in the same locked piece that books it.
10. **The shared pauses** (`picture_waits`, `library_waits`) are lists that several threads would empty at once. Same lock or their own.

## Tests I want to see

- Room for exactly one more call, four threads start together: one is sent, three are refused, booked is not above the limit. Once for the run's
  limit, once for the owner's amount, once for the day.
- Four answers in mixed order: at every moment booked is at least the exact sum, at the end at most one cent above it.
- One of four times out, one is refused (400), one meets "no credit": the others are booked, nothing stays SUBMITTED.
- Four threads: the spend file, the job's database and the shared record show the same sum, and every row names its step.
- Stopped in the middle and continued: no finished question is sent again.
- One call alone does exactly what it does today: the present money tests pass unchanged.

## Read at 06:14: the lock, branch `feat/one-booking-at-a-time`, commit `52c3c58`

**Right.** Points 1 to 5 and 9 are in it. Tried on a copy with made-up answers: 6 threads, 120 questions, some refused, late or broken off. Exact
31.73 cents and 5 broken-off calls at 1 cent, booked 37; job database and shared record agree on every row. Its own tests and the other
money tests were still to be run by Visuals. Asked for: measure `elapsed` before the lock is taken back.

Still to come with the threads: points 6, 7, 8, 10 and the main thread's own writes, and a new one:

11. **Near a limit four at once are refused although the money is enough,** because each open question holds a whole cent. Tried with 3 cents left:
    one after the other 8 of 8 answered, four at once 5 of 8. At the owner's amount for the run this would end the video. When money is short
    only because of open questions, wait until one is booked and look again. Never lower the reserve.

## Read at 09:15: the threads, branch `feat/load-and-ask-at-once`, commit `e48a43b`

**Booking right** (points 6, 7, 8, 10, 11). Equal questions cannot be paid twice: the second one is refused before it is sent. The reserve stays 1 cent
up to 30,000 characters with 32 pictures.
- **Must change:** `affordable()` does not know the day's limit. Open questions hold a whole cent each, so near the limit of the day four at once pass
  it earlier than one after the other, and that turns the kill switch on for every session. Tried at 10:00 with 3 cents left in the day and eight questions: one after the other 8 answered and the kill switch stayed off; four at once 3 answered and it went on; `affordable()` had said 48.
- **Should change:** a stop by the user does not stop the threads; 23 of 24 made-up jobs were still done.

## Tried at 11:40: the repaired commit `59dc86e`

**Passed.** Eight questions of 0.25 cents, one after the other and four at once, five times each, always the same:

| Left in the day | One after the other | Four at once | Kill switch |
| --- | --- | --- | --- |
| 6 cents | 8 of 8 | 8 of 8 | off |
| 3 cents (failed before) | 8 of 8 | 8 of 8 | off |
| 2 cents | 4 of 8 | 4 of 8 | on, both ways |
| 1 cent | 1 of 8 | 1 of 8 | on, both ways |

`affordable()` now counts the day and the owner's test amount. A stop by the user: 12 of 24 made-up jobs done, before 23. The trial is kept in `first_video\trial_days_limit.py`.
