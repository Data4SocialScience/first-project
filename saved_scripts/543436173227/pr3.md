**The new script stage, beside the old one and not connected.** Built on the planted-error branch; merge that one first.

`src/vp/scripting/` makes fact cards with exact quotes, picks one of three openings, writes the script, checks every sentence with a second company's model, repairs only what failed (at most two rounds) and does a read-aloud edit. What still fails is deleted. Long scripts lose whole sentences; thin material gives a shorter video.

- Nothing in the pipeline imports it, and a test keeps it that way.
- It refuses to run when writer and checker come from the same company.
- An address must be in the fact cards or the client's call to action, and a guarantee, discount or "free" must be the client's own, as in #57.
- Fewer than two independent sources still stops a news or explainer job.
- Research is smaller for short videos: 3 questions and 4 pages up to 75 seconds.

## Proof
31 free tests on saved pages pass; `ruff` and `mypy` are clean. **All model replies are written by hand; no real model has run it.** Its costs are calculated, not measured.

## Later
New fields in `capabilities.py` wait for Voice. Connecting it in `pipeline.py` waits for a turn.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
