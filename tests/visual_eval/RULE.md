# Test A: how the picture model is chosen

Written on 28 December 2026, before the first paid call. `scripts/visual_eval.py` follows it and
refuses to go on if this file, the questions, the limits, the pictures or the owner's answers
change after the first paid call.

1. **Four models:** GPT-6 Luna, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, GPT-6.1 Terra. All get
   the same pictures, questions and settings.
2. **Round 1:** each model judges all 69 items once.
3. **Round 2:** every model that passed round 1 judges all 69 items again, in another order and in
   other groups. No two items that were in one group in round 1 are in one group again.
4. **A round is passed** if no shot from the list of faults passes, at least 95% of all bad items
   are rejected, and at most 15% of the good items are lost. "Unsure" items do not count. An item
   without a usable answer counts as rejected.
5. **The winner** is the cheapest model that passes both rounds, by the real cost of its two
   rounds.
6. **If no single model wins,** one pair is worked out from the saved answers, without new calls:
   GPT-6 Luna and Claude Haiku 5.5. An item fits only if both say so. The pair must pass every
   round in which both have answered. If that is only round 1, the report says so, because it is
   weaker proof. No other pair is tried.
7. **A call that may have been paid is never sent again.** If its answer is lost, or comes from
   another model than we asked for, that round is "not finished". A round that is not finished is
   neither passed nor failed, and its model cannot win.
8. **If nothing passes,** the result is "no model passes". The limits are not changed.
