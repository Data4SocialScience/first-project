**A client's own web address and phone number stay in the script; anybody else's is still stopped.** Built on #57; merge that one first.

## What was wrong
- The script writer dropped a closing sentence that ended in the client's address ("Order at example.com/noor."), because it read the full stop as part of the address. It also did not recognise the address without `www.`, or the phone number in Urdu digits.
- A client's own finished text was stopped as soon as it named their website or phone number.

## Now
- The writer recognises the address and number in all these forms.
- A client's own text may name the address and phone number from the brief's `cta`, and nothing else. The text itself does not count as proof; it is checked like any other script.

## Still stopped, with tests
Another page on the client's site, another website, another phone number, "Call 0300 1234567 and save 9000 rupees", a price that shares digits with the phone number, and any address or number when the brief has no `cta`.

## Proof
23 new tests. 10 of them fail without the repair: the cases where the client lost their own address or number. The cases that must be stopped were stopped before and still are. 333 tests around the script writer, the fact check and supplied narration pass on this branch. No model was called. The full suite has not run. CI does not start (billing).

**Good to know:** a client who brings their own text must put their address or number in the brief's `cta`. Otherwise the job stops. This is now in `docs/SUPPLIED_NARRATION.md`.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
