# Plan: voice

Voice lead, 26 December 2026, brought in line with the owner's decisions on 27 December. Sources and prices: `RESEARCH_voice.md`. Nothing is paid.

**Decided by the owner on 27 December (decision 7 in `roles/advisor/DECISIONS_FROM_OWNER.md`):**
- Build steps 1, 3 and 4 now. They cost nothing.
- Keep today's voice and today's model (`eleven_v3`). The final voice is chosen later, so another voice or company must fit in without a rebuild.
- Steps 2 and 5, the paid tests, are postponed. There is no test money, no new provider and no new account for now.

**State:** step 1 is built and waits for the check and the merge. Steps 3 and 4 have not started.

## 1. Recommendation
**Now: keep today's ElevenLabs voice and model, and build around it** a step that prepares the text for speaking, an automatic listener, and our own word times.

**Later, when the voice is chosen: move from v3 to the new v4,** with a small set of chosen voices. For Urdu, v4 must first win a blind listening test against Uplift AI, a company that makes only Pakistani voices, and Cartesia. The owner's ears decide.

**Why**
- v4 costs the same as v3, supports Urdu, and listeners prefer it clearly in English. For Urdu there is no proof yet, so we test before we choose.
- The engine is only half of the problem. December's speed and caption problems most likely came from our own settings and from wrong word times. A new engine alone would not fix them.

**Faults found in today's code** (all from real files or the code; each gets a test)

| Fault | Effect |
|---|---|
| Urdu speed is set to 12 characters a second. That was measured on the offline test tone, not on a voice. Four real Urdu recordings give 15.5 to 16.1 | Urdu scripts come out about 24% too short, and a strict run stops after paying |
| ElevenLabs sometimes gives the last words no time at all (3 words at 76.08 s; the audio ends at 76.88 s) | Zero-length captions; the presenter step refuses the voice |
| When a long text is sent in parts, the next part is placed after the last word, not after the end of the audio | Word times drift |
| The voice named in the profile is never used; one voice is fixed in the code | No choice of voice |
| The "already paid" key does not contain the voice or the model | After a change of voice, the old recording would come back |
| Voice cost is booked at $0.30 per 1,000 characters; the list price is $0.08. The forecast also counted 14 characters a second instead of 16, and rounded down | Videos look more expensive than they are, while the forecast has too few characters. **$0.30 stays** until the price of the owner's own plan is confirmed; the forecast is repaired |

## 2. How it will work
1. **Choose the voice (later).** For now every video uses today's voice. Its name and model stand in the profile, and changing them there is enough. Later: a list of about 8 approved voices: a woman and a man for Urdu and for English, in a calm and an energetic version. Each has its own measured speed, proof of rights and notice period. The system picks one from language, audience and type of video. The client may hear samples and pick another.
2. **Prepare the text.** Numbers, dates, money and short forms become spoken words by fixed rules, in Urdu and English. A language model marks only difficult names and Urdu words with two readings. A check makes sure that no number, name or fact changed. The captions keep the original text.
3. **Speak in parts of at most 40 seconds,** always ending at a sentence. A bad part can then be redone alone, and presenter parts can join in a pause.
   **One number for everyone: 40 seconds.** Script ends a sentence at least every 40 s, and Voice and Presenter cut there. The 45 s in the presenter step stays as its technical limit, which leaves 5 s of room when a voice speaks slower than expected.
4. **Listen automatically.** A free speech recogniser writes down what it hears and compares it with the text. It looks for missing, repeated or wrong words and numbers, bad pauses, clipping, and jumps in loudness or voice between parts. A part with a clear fault is made once more, never more than once. If a serious fault remains, the run stops with a clear message.
5. **Measure the word times ourselves** on the finished audio, with one method for every engine. ElevenLabs' own times are the cross-check.
6. **Fit the length.** The script gets the measured speed of the chosen voice. A small difference is corrected by at most 5% in speed. The 15% limit stays. After this step the voice is final.

**Client recordings:** today a client must supply a word-time file, which no client can make. With step 5, the audio alone is enough.

## 3. How we will know that it works
**Machine, on 10 new topics (5 Urdu, 5 English; news, explainer, marketing):**
- every word has a start before its end, and no word lies outside the audio;
- real length within 8% of the forecast in 9 of 10;
- 20 recordings with faults added on purpose (word removed, repeated, number changed): at least 19 are found, with at most 1 false alarm in 20 good ones.

**Owner, about 20 minutes, wearing headphones:**
- a page with the clips, without engine names. Score 1 to 10: does it sound like a real person, is the pronunciation right, does the feeling fit? Mark every wrong word;
- the same page highlights each word as it is spoken. Say where the highlight is early or late.
- **Pass:** 8 or more on average, none under 7, no wrong number or name, no visible lag.

A machine score for "naturalness" is not used as proof: in the only Urdu study found, it did not match what listeners thought.

## 4. What Voice needs and gives
| Area | Voice needs | Voice gives |
|---|---|---|
| Script | Text in segments with fixed ids, digits as digits, a tone per segment, a few words to stress, English words marked | The speed of the chosen voice, **before** writing starts |
| Editing | Final loudness and music stay with Editing | One WAV with even loudness; per word: caption text, start, end, segment; a list of real pauses for cuts |
| Presenter | Which face, so that the voice fits | The same WAV with exact length, and safe places to join |
| Visuals | – | Start and end of every sentence |
| Platform | #49 merged; a second try of a part counted as a new, budgeted call | True cost per call |

**Checked against the Script and Presenter plans of 26 December; they fit.** Script measured the same Urdu speed independently. Both of us list the change in `config/targets.yaml`: proposed that Voice makes it in step 1, and Script does not. The Script plan already ends a sentence every 40 s. The order is voice, Editing's cut plan, lips, final edit; the voice does not change after that. The Visuals and Editing plans, written later, ask for the same things: word times without zero lengths and a list of real pauses.

## 5. Steps, in order
| Step | What | Files | Cost |
|---|---|---|---|
| 0 | Later, before the voice is chosen: the owner listens to free samples and checks the notice period of the voice | – | $0 |
| 1 | **Merged on 27 December.** Repair the six faults above | `config/targets.yaml`, `profiles/targets.py`, `profiles/stack_profile.py`, `providers/elevenlabs.py`, `contracts/capabilities.py`, `ledger/estimate.py`, voice part of `pipeline.py` | $0 |
| 2 | **Postponed.** Blind test: v3, v4, v4 Turbo, Uplift, Cartesia for Urdu; v3, v4 and v4 Turbo for English | a small script, no product code | at most $2.00, not approved |
| 3 | **Built, except the automatic listener,** which waits for the OK for the models. Text preparation, parts of 40 s that can be redone alone, one retake for faults that can be measured without a model. The voice list comes with the choice of the voice | new `src/vp/voice/`, `providers/elevenlabs.py` | $0 |
| 4 | **Now, after step 3.** Own word times; client recording without a word-time file | `src/vp/voice/`, `adapters/supplied_narration.py` | $0 |
| 5 | **Postponed.** Final test on 10 new topics | – | at most $2.00, not approved |

Step 1 is small and helps Script, Editing and Presenter at once, so it goes first. `pipeline.py` is shared: the turn of Voice ends when step 1 is merged. The old speed values in `providers/ollama.py` follow after Script's fact-check repair; they are only used when `config/targets.yaml` cannot be read.

Steps 3 and 4 need free models on our own computer (sizes in the handover). They are downloaded only after the owner's OK.

**v4 Turbo** costs half of v4 ($0.04 per 1,000 characters), so about 4 cents less per minute. ElevenLabs made it for live conversation and recommends v4 for narration. It joins the later blind test as one more voice, for a few cents. It wins only if the owner hears no difference.

## 6. Cost per finished minute
| | |
|---|---|
| Voice, about 950 characters in Urdu and 1,020 in English | $0.08 |
| Second tries (estimate: 1 part in 7) | $0.01 |
| Listening and word times on our own computer | $0.00 |
| **Expected** | **about $0.09** |
| Worst case, every part made twice | $0.16 |

These are list prices. Until the price of the owner's plan is confirmed, voice is booked at $0.30 per 1,000 characters, about $0.29 a minute.

Not included: the monthly plan. If ElevenLabs asks for its Scale plan ($299 a month), that includes voice for roughly 1,850 to 3,850 minutes (their two price pages differ).

## 7. Considered and rejected
- **Only switch the engine:** leaves the faults in section 1.
- **Our own open model now:** the only permitted Urdu model scored 2.2 to 2.7 of 5 with native listeners. Look again in a year.
- **Free Edge voices, as many video tools use:** no clear right to use them in a paid product.
- **The whole script in one call:** v4 can do it, but one wrong word would mean paying for everything again.
- **A person who corrects pronunciation:** against the goal. Corrections found automatically are saved per client.

## 8. Risks and what I am unsure about
- **Rights in a SaaS.** ElevenLabs forbids offering its service inside a product below the Scale plan. Whether a finished video counts is unclear. Ask in writing before the first paying client.
- **Today's voice may be withdrawn** by its owner. Some older ElevenLabs voices end on 31 December 2026; ours is probably a different type, but it has not been checked.
- **Word times for Urdu** from the free aligner are not proven. If they fail, we keep ElevenLabs' times with the repair from step 1. Uplift gives no word times, so it can only win if the aligner works.
- **Urdu recognisers make mistakes too.** The listener may miss a wrong vowel (اِس and اُس). Only a native listener hears that.
- **v4 with word times** is documented, but we have never tried it. The first test clip will show it.
- **v4 changes over time,** says ElevenLabs. A fixed set of test sentences is repeated when the model changes.
- English words inside Urdu: today's script rules demand Urdu letters. Uplift advises Latin letters for better pronunciation. The test compares both; then Script and Voice decide together.
- Not checked: I could not hear any audio, and I did not open the five December videos.

## 9. Decisions for the owner
**Answered on 27 December:** the $2.00 trial and the new accounts are postponed.

**Open:**
1. **May the free models be downloaded** for the automatic listener and our own word times? Names and sizes are in `roles/voice/HANDOVER.md`.
2. **Which plan does the owner have at ElevenLabs, and what does it cost?** Until this is known, voice is booked at the higher price.
3. **Whose voice when the client's own face speaks?** I recommend: a voice from our list that fits the person, or the client's own recording. Copying the client's voice comes later, only with recorded consent.
4. **Ask ElevenLabs in writing** whether our product needs the Scale plan. I can draft the message. This is needed before the first paying client, not now.
