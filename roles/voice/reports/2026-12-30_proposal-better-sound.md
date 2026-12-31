# Proposal: better sound quality for the voice

30 December 2026, Voice lead. Read for free on the public pages of ElevenLabs; no call to our account, nothing changed. Sources: [API reference](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps), [text to speech](https://elevenlabs.io/docs/overview/capabilities/text-to-speech), [prices](https://elevenlabs.io/pricing), [API prices](https://elevenlabs.io/pricing/api). Their help page about formats could not be opened.

**Proposal: order the voice as `wav_48000` instead of `wav_24000`, if our plan gives it. Stay on the $6 plan. Do it together with the next voice change, not as a hurry.** The gain is small to medium: the voice is clear today and would sound a little brighter. Upgrading the plan only for this is not worth it.

| Format | Plan needed | Fits our program |
|---|---|---|
| `wav_24000` (today) | ours (Starter, $6) | yes; everything above 12,000 Hz is missing |
| `wav_32000` | no higher plan is named | not for the speaking person: that step refuses 32,000 |
| `wav_44100` | **Pro, $99 a month** | yes |
| **`wav_48000`** | **not stated**; only 44,100 is named as Pro | **yes, everywhere; the finished video has 48,000 too** |
| `mp3_44100_128` | their standard format, no higher plan is named | needs a new unpacking step: we join and check WAV parts |
| `mp3_44100_192` | Creator, $22 (one page), Pro (another page) | same new step |

**Cost:** the price is given per character, 1 credit each for `eleven_v4`; no page names a different price for another format. So probably the same credits, but this is not promised in writing. (Our trial was billed at 0.4 credits a character, less than that page says.)

**Not stated by ElevenLabs:** whether Amjid really speaks with more high tones at 48,000, or whether the sound is only enlarged. Only a test shows it.

**Old recordings:** every voice recording since 11 December is `wav_24000`, and the format is part of the "already paid" key. Without care, a job started before the change would pay for its voice again when continued, also when an earlier call has an unknown outcome. Finished videos are not affected. My change would therefore look for the old key first and use the old recording: **then every old recording still fits**, and only new texts are ordered in the new quality. One video must not mix both qualities.

**Steps, after a yes**
1. Program change with the old-key rule and tests (free, small pull request).
2. One paid trial: the 271 characters of Amjid's first trial, at most $0.09 booked. It answers all three open points: plan, credits, real high tones. It needs the owner's "run the test". If our plan refuses the format, the error should cost nothing, and we stay with today's format.
3. The owner hears both versions without knowing which is which. Only if the new one is better does it stay.
