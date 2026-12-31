# Report: Voice, 27 December 2026

**The six repairs are done and wait for your check:** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/55 (branch `fix/voice-six-faults`, from main `6c4c0fe`). No paid call, no new provider, today's voice and model unchanged.

**Results 2 and 3 have not started** (text preparation, parts, listener; own word times). I stopped here because Script, Editing and Presenter wait for this merge, and because the listener and the word times need free models that the owner must first allow me to download.

## Done
| Fault | Now |
|---|---|
| Urdu speed 12 | 16, from four real narrations |
| Last words without time | Every word has a start before its end, inside the audio. The real example (three words at 76.08 s) now fills the time up to 76.88 s |
| Length from the last word | From the audio itself, also for the start of the next part. Cut-off audio stops the run |
| Voice in the profile without effect | Voice and model go from the profile to the provider. Another ElevenLabs voice needs one changed line |
| "Already paid" key without voice and model | Both are in the key. Recordings paid earlier keep their old key and are not paid again |
| Price | **Stays at $0.30 per 1,000 characters**, because I could not confirm what the owner's plan costs. It now stands in one place in Voice's own code and never rounds down. The forecast counted too few characters; that is repaired |

## Proof
- 20 new tests: all fail on today's main, all pass with the repair. One runs the real payment record: old recording, restart, new code, nothing is sent again.
- I also ran the repair over the word times of three real recordings: only the three broken words changed.
- The tests for voice, script length, spending, presenter and the end-to-end runs pass.
- **Changed existing tests:** two state the configured speed and now say 16. Ten files had sample scripts sized for 12; they now set 12 themselves and check the same as before. One login test got sound of the length it claimed to have.

## Not tested
- **The full suite has not run.** It needs a turn from you, before the merge.
- No real ElevenLabs call, and nobody has listened to anything.
- The time given to words without time is an estimate, by word length. Real times come with result 3.

## Your questions
- **40 or 45 seconds?** 40 for everyone: Script ends a sentence at least every 40 s, Voice and Presenter cut there. The 45 in the presenter code stays as a technical limit and leaves room when a voice is slower than expected.
- **v4 Turbo?** Yes, as one more voice in the later blind test. It costs $0.04 instead of $0.08 per 1,000 characters, about 4 cents less per minute, and Urdu is on its list. ElevenLabs made it for live conversation and recommends v4 for narration, so it wins only if the owner hears no difference.

## Open
1. **Owner:** may I download three free models from huggingface.co, 4.7 GB together? Names, licences and sizes are in `roles/voice/HANDOVER.md`.
2. **Owner:** which ElevenLabs plan is it, and what does it cost a month?
3. **Coordinator:** a turn for the full suite.
4. **Coordinator:** `providers/http.py` has its own voice price and rounds to the nearest cent, so it can book half a cent too little at $0.30. Far below the real risk, but it should use the same function. The file belongs to nobody now.
5. The old value 12 in `providers/ollama.py` follows after Script's repair is merged.
