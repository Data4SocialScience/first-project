# Research: voice

Voice lead, 26 December 2026. Every link below was opened that day. Nothing was installed, run or paid for. I cannot hear audio, so no statement here about how something sounds is my own.

**Short answer:** stay with ElevenLabs but move from v3 to v4, test two challengers for Urdu (Uplift AI and Cartesia), and measure word times with our own free aligner instead of trusting the provider.

## 1. What our own recordings show
Measured from real files in `archive\vp_run\objects` and `archive\avatar_screen\quick_test`.

| Urdu narration | Length | Characters per second |
|---|---|---|
| `art_b75d24b43ab3` | 80.6 s | 15.5 |
| `art_e895dc15ba4e` | 76.9 s | 15.9 |
| `script_to_video/20261023T203411Z` | 20.7 s | 15.9 |
| `art_0b73ccf89d0a` | 83.4 s | 16.1 |

- **The configured 12 is wrong, because it was never a real voice.** The sample named in `config/targets.yaml` (`art_9aaf11e2ff6a`) has exactly 156 words per minute and no pauses. That is the offline test tone (`FakeVoice`, 2.6 words per second), not ElevenLabs. The earlier note of 16 was right.
- A script written for 12 runs about 24% short in the real voice. The limit is 15%, so a run in strict mode stops after the voice is paid.
- English: 17.0 in the one real run with saved word times (`job_1cda155ea853`). 16 is close enough until each voice is measured.
- **Zero-length captions come from the provider.** In `art_f3108da73653` the last 3 words all start and end at 76.08 s, but the audio runs to 76.88 s.
- **Pauses:** the word times show 0.02 to 0.05 s after a sentence. The audio has silences of 0.25 to 0.71 s (threshold −38 dB).

## 2. Voices and engines

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [ElevenLabs v4](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4) | Newest model; emotion, steady voice, native accent; Urdu is on its list. Listeners rank it well above v3 in [Artificial Analysis](https://artificialanalysis.ai/text-to-speech/leaderboard) (1342 against 1199, an English test) | Main engine. [$0.08 per 1,000 characters](https://elevenlabs.io/pricing/api), same as v3. Understands phonetic spelling. Its limits: no speed or style slider | Paid plans allow commercial use. For a SaaS see section 5 | Yes | **Use**, after the owner's listening test |
| ElevenLabs v3 (today) | Same provider, now "previous generation" | Comparison in the test. [Joining of requests](https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/request-stitching) does not work with v3 | Same | Yes, older | Replace |
| [Uplift AI, Orator](https://docs.upliftai.org/orator) | Made for Pakistan: [82 voices](https://docs.upliftai.org/orator_voices), including news anchors, narrators and a teacher. Mixes Urdu and English | Challenger for Urdu. [$50 a month for 25 hours](https://upliftai.org), about $0.03 a minute. No word times in its API, so it needs our aligner. No independent quality test found | [Terms](https://upliftai.org/legal/terms-of-service): we own the output, but reselling the service needs written consent | Yes | **Test** |
| [Cartesia Sonic 3.6](https://docs.cartesia.ai/build-with-cartesia/tts-models/latest) | Natural pacing, [word times](https://docs.cartesia.ai/api-reference/tts/sse) | Second challenger. Urdu is new in this version, so unproven | Commercial use from the [$5 plan](https://www.cartesia.ai/pricing) up; not on the free plan. They may train on our text ([terms](https://www.cartesia.ai/legal/terms)) | Yes | **Test** |
| [Gemini 3.8 Flash TTS](https://aistudio.google.com/docs/speech-generation) | Directed by plain instructions | Nothing now. Urdu is not on its language list, although an older version did well in the study below. Price doubles on 1 January 2027 to about $0.027 a minute | Commercial API | Yes | Skip for Urdu; possible English reserve |
| [Azure Speech](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts) | Pakistani voices (Uzma, Asad, and Ghalib in the newer "Dragon" type) and word times | Emergency reserve. In the study below, its standard-type voice scored only 3.1 to 3.4 of 5 with Urdu listeners | Commercial service | Yes | Reserve |
| Edge TTS, used by [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | Free and popular | The idea of taking captions from word times | Free access without a key; I found no licence for paid use | Yes | Skip |

## 3. Open models (we could run them ourselves)

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) | The only open model here that is allowed and officially speaks Urdu | Nothing now. In the study it added words that were not in the text; listeners gave 2.2 to 2.7 of 5 outside emotional speech | Apache 2.0, allowed | Yes | Skip, look again yearly |
| [MMS-TTS Urdu](https://huggingface.co/facebook/mms-tts-urd-script_arabic) | Small and fast | – | CC-BY-NC, **not allowed** | No | Skip |
| [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) | Very many languages | – | Code Apache, model CC-BY-NC, **not allowed** | Yes | Skip |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) | Good open voices | English reserve one day | Apache 2.0, allowed | Yes | Skip: neither lists Urdu |

## 4. Word times, numbers and checks

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [torchaudio `forced_align`](https://github.com/pytorch/audio) | Finds when each known word is spoken | The method for our own word times, for any engine and for client recordings | BSD-2, allowed | Yes, in maintenance; this function stays | **Use** |
| [wav2vec2 Urdu 300M](https://huggingface.co/kingabzpro/wav2vec2-large-xls-r-300m-Urdu) | Small Urdu listening model | Listener for the aligner, first choice to try | Apache 2.0, allowed | Yes | **Test** |
| [Omnilingual ASR](https://github.com/facebookresearch/omnilingual-asr) | 1,600 languages, includes Urdu in Arabic script | Second choice for the aligner. At most 40 s of audio at once | Apache 2.0, allowed | Yes | **Test** |
| [wav2vec2-base-960h](https://huggingface.co/facebook/wav2vec2-base-960h) | English | Listener for the English aligner | Apache 2.0, allowed | Stable | **Use** |
| [ctc-forced-aligner](https://github.com/MahmoudAshraf97/ctc-forced-aligner), [WhisperX](https://github.com/m-bain/whisperX) | Ready-made aligners | Their handling of long audio and unmatched words | Code BSD-2, allowed. The first one's **default model is not** (CC-BY-NC) | Yes | Learn from it |
| [Qwen3 Forced Aligner](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B) | Very exact | – | Apache 2.0 | Yes | Skip: 11 languages, no Urdu |
| [ElevenLabs Forced Alignment](https://elevenlabs.io/docs/overview/capabilities/forced-alignment) | Aligns a recording by API | – | Paid API | Yes | Skip: Urdu is not on its list |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) with [Whisper large-v3](https://huggingface.co/openai/whisper-large-v3) | Writes down what it hears, includes Urdu | Listens to our voice and compares it with the script | MIT and Apache 2.0, allowed | Yes | **Use** |
| [ElevenLabs Scribe v3](https://elevenlabs.io/docs/overview/capabilities/speech-to-text) | Speech to text by API, [$0.20 an hour](https://elevenlabs.io/pricing/api) | Reserve listener. For its older version ElevenLabs itself puts Urdu in the weak group (25 to 50% wrong words) | Paid API | Yes | Reserve |
| [NeMo text processing](https://github.com/NVIDIA/NeMo-text-processing), [num2words](https://github.com/savoirfairelinux/num2words) | Turn numbers into words | How they split the work into types: date, money, percent. Neither supports Urdu | Apache 2.0; LGPL | Yes; slow | Learn from it, write a small Urdu one |
| [Urdu TTS study](https://arxiv.org/html/2608.02235) (preprint, December 2026) and its [scripts](https://github.com/alijafarkamal/Urdu-TTS-Domain-Eval) | 240 Urdu sentences, 4 systems, 20 native listeners | **Which machine check to trust** (see below); four kinds of text for our test | Scripts MIT. The audio is for non-commercial research only: do not use it | Yes | **Learn from it** |
| [EmergentTTS-Eval](https://github.com/boson-ai/EmergentTTS-Eval-public) | Lets an AI model judge emotion and hard words | Ideas for difficult test sentences | Apache 2.0 | Yes | Learn from it |

**The most useful finding.** In the Urdu study, listeners' scores for formal, conversational and story texts followed how well a speech recogniser understood the audio (correlation −0.78 and −0.87). They did not follow the popular automatic "naturalness" score (UTMOS). So a machine can find wrong, missing and unclear words, but **no machine score can replace a listener for naturalness in Urdu.** All systems were weakest in emotional speech.

## 5. Rights: what a SaaS must know
- **ElevenLabs separates using the output from offering its service.** Its [OEM terms](https://elevenlabs.io/oem-terms) forbid bundling the service into a product for customers on the Free, Starter, Creator and Pro plans; that needs Scale ([$299 a month](https://elevenlabs.io/pricing)) or higher. They also require certain clauses in our client contract and written consent before selling to government bodies. Our clients only receive a finished video, so it is not clear that these terms apply. **Ask ElevenLabs in writing before the first paying client.** This is my reading, not legal advice.
- **A library voice can disappear.** A voice in the ElevenLabs library belongs to someone who can withdraw it, sometimes [without notice](https://elevenlabs.io/docs/eleven-creative/voices/voice-library). "Infinity" voices, made by ElevenLabs from licensed recordings, stay. Their older "Default" voices [end on 31 December 2026](https://elevenlabs.io/docs/overview/capabilities/voices). Our fixed voice is a library voice according to the run log of 15 December; its notice period is not known.
- **Copying a client's voice** works from one to two minutes of audio in v4, and is only allowed with that person's recorded consent.

## 6. What I really recommend
1. ElevenLabs v4 as the main engine, with "Infinity" voices.
2. Uplift AI as the challenger for Urdu, decided by a blind listening test.
3. Our own aligner (torchaudio with a permitted model) for word times, for every engine and every client recording.
4. faster-whisper as the automatic listener that finds wrong and missing words.
