# Report: voice plan, 26 December 2026

## Done
- `plans/RESEARCH_voice.md`: about 25 engines, models and tools, with licences and a clear choice.
- `plans/PLAN_voice.md`: the plan, first version, for the owner.
- A short note with the measured facts for the other planners, in the shared notes folder.

No product code was changed and no money was spent. In `work\voice` only the Python environment (`.venv`) was created.

## Recommendation
ElevenLabs stays, but v4 instead of v3, if it wins a blind Urdu test against Uplift AI and Cartesia. Around it: chosen voices, a text-preparation step, an automatic listener, and our own word times.

## Proof
- **Urdu speed is about 16 characters per second, not 12.** Measured on four real recordings (262 s in total). The 12 came from the offline test tone.
- **Likely cause of the zero-length captions:** in a real October recording, ElevenLabs gave the last 3 words no time, while the audio runs 0.8 s longer. The December files are not on this PC, so I could not check them.
- The other four faults in the plan were found by reading the code in `src/vp/providers/elevenlabs.py`, `pipeline.py` and `ledger/estimate.py`. I did not run a test for them.
- Prices, licences and terms come from the providers' own pages, opened on 26 December.

## Not tested
- I cannot hear audio. Nobody has judged any voice yet.
- v4, Uplift, Cartesia and the free aligner were not tried.
- The five December videos were not opened.
- The notice period of today's voice was not looked up (it needs the ElevenLabs account).

## Questions for the owner
1. A trial of at most $2.00, after #49 is merged? It also needs accounts at Uplift AI and Cartesia.
2. Whose voice speaks when the client's own face is on screen? Suggested: a voice from our list or the client's own recording; copying a voice only later, with recorded consent.
3. May I draft a message to ElevenLabs asking whether our product needs their Scale plan ($299 a month)?
