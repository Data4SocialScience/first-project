# Research: script (brief, research, story, tone, fact checking)

Script lead, 26 December 2026. Every link below was opened on that day (page, README, licence field or model card). Nothing was installed or run. "Quality" claims made by a seller are marked as such. Plan: `PLAN_script.md`.

## What we found in our own system

| Finding | Proof |
|---|---|
| **The fact check for news and explainers does not compare the script with the source.** A sentence counts as "supported" as soon as it carries a known claim number. | `src/vp/source_gate.py`, `review_script_claims`: its own comment says "This does not compare script text with source text". Offline test, no cost: "Harvard proved that homework cures anxiety" came back **supported**, with a source that says nothing like it. |
| **The marketing check only notices new numbers and web addresses.** | `classify_offer_fact_claim`: "Our app guarantees better grades and is approved by doctors" came back **supported** by the fact "Our tutoring app has short daily lessons". In the real coffee script, "guarantees smoother and balanced flavors" passed the same way. |
| **The writer decides what is opinion**, and opinion is not checked. | `_is_opinion_claim` trusts the writer's own `is_opinion` mark. |
| **The writer gets almost no material.** A "claim" is simply the first 240 characters of a page, one per source, often menu text. The writer sees at most 2,000 characters per page and 8,000 in total. | `extract_source_claims`; `MAX_PER_SOURCE_EXCERPT_CHARS` in `src/vp/providers/ollama.py` |
| **The Urdu length plan is wrong.** Four saved Urdu recordings run at 15.5, 16.1, 16.0 and 15.9 characters a second. The setting is 12, taken from one 10-second sample. An Urdu script written to plan comes out about 25% short, and the voice check allows 15%. | Voice timing files in `archive\vp_run\objects\tenant_default` (`art_1cb9e08a74c1`, `art_e42454b86547`, `art_f3108da73653`) and one in `archive\avatar_screen` |
| **Patches instead of a method.** About 190 English words sit in a list only to decide whether a capital letter is a new name. | `_ENGLISH_SENTENCE_STARTERS` in `ollama.py` |
| **`gpt-4o`, used for every text step and for judging footage, is switched off on 14 January 2027.** | [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations) |

## Methods and tools

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [STORM](https://github.com/stanford-oval/storm) (Stanford) | Researches a topic by asking questions from several viewpoints, then outlines, then writes. Peer-reviewed. | The question step: "what would a parent, a teacher, a sceptic ask?" | MIT, yes | Last change Sept 2025 | **Learn.** It writes encyclopedia articles, not speech |
| [GPT Researcher](https://github.com/assafelovic/gpt-researcher) | Plans questions, reads many pages, merges them | Planner + readers split; cheap model reads, strong model writes | Apache-2.0, yes | Yes, active | **Learn.** Large dependency for a small part |
| [Open Deep Research](https://github.com/langchain-ai/open_deep_research) | Similar | Nothing extra | MIT, yes | **Archived** | Skip |
| [Trafilatura](https://github.com/adbar/trafilatura) | Pulls the real article text and date out of a web page | Replaces our menu-text "claims" | Apache-2.0, yes | Yes | **Use** |
| [SAFE](https://github.com/google-deepmind/long-form-factuality) (Google DeepMind) | Splits a text into single facts and checks each one | One fact at a time, judged only against evidence | Code Apache-2.0, texts CC-BY, yes | June 2026 | **Learn** |
| [VeriScore](https://github.com/Yixiao-Song/VeriScore) | Checks only sentences that can be checked | Separate "checkable" from "advice, question, feeling" first | Apache-2.0, yes | Dec 2025 | **Learn** |
| [Claimify](https://arxiv.org/abs/2502.10855) (Microsoft, paper) | Pulls out claims with their context, so meaning is not lost | Give the checker the neighbouring sentences | Paper, idea only | n/a | **Learn** |
| [MiniCheck](https://github.com/Liyan06/MiniCheck) | Small model: "does this document support this sentence?" | The exact question our checker must ask | Code Apache-2.0, Flan-T5 model MIT, yes. The better **7B model needs a commercial agreement: no** | Aug 2025 | Learn; built for English |
| [LettuceDetect](https://github.com/KRLabsOrg/LettuceDetect) | Marks the exact unsupported words | Possible free second check later | Code MIT; [v2 mmBERT model](https://huggingface.co/KRLabsOrg/lettucedect-v2-mmbert-base) Apache-2.0, yes | Yes, active | **Trial later.** Urdu not proven |
| [HHEM](https://huggingface.co/vectara/hallucination_evaluation_model) (Vectara) | Scores a text against its source | Same idea | Apache-2.0, yes | Oct 2026 | Skip for now |
| [mDeBERTa multilingual NLI](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7) | Free yes/no entailment in many languages | Fallback second check | MIT, yes | 2024, stable | Trial only if the main check needs help |
| [UrduFactCheck](https://github.com/mbzuai-nlp/UrduFactCheck) ([paper](https://arxiv.org/abs/2505.15063)) | The only fact-checking set for Urdu, made with native speakers | How to test Urdu checking | **GPL-3.0: do not copy the code** | June 2026 | **Learn** |

## Hooks, story, marketing copy

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [marketingskills](https://github.com/coreyhaines31/marketingskills), files `ad-creative/references/hook-system.md` and `copywriting/SKILL.md` | The clearest hook method we found: a hook is **picture + spoken line + text on screen**, and the three must not say the same thing | The three-part hook (fits the owner's bold openings); audience → motive → format → hook | MIT, yes | Yes, active | **Use** the ideas, adapted text allowed with the licence notice |
| [OpenReels](https://github.com/tsensei/OpenReels), `prompts/playbook.md` and `critic.md` | 12 hook types paired with 6 story shapes; a critic that must name the exact fault | Choosing a story shape per topic instead of "always three steps"; critic gives concrete repair notes. Its "shocking" hook lines are clickbait: leave them out | MIT, yes | April 2026 | **Learn** |
| [humanizer](https://github.com/blader/humanizer) | List of signs that text was written by AI, with "do not change facts" rules | Final read-aloud edit in English | MIT, yes | Yes, active | **Use** parts, for English. Urdu needs its own list |
| [Fabric](https://github.com/danielmiessler/Fabric) | Large prompt collection, e.g. `analyze_claims` | Little that is specific to video | MIT, yes | Yes, active | Skip |
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | Most popular one-click video maker (about 150,000 stars) | A warning: its script prompt is eight formatting rules, with no research, story or fact check | MIT, yes | Yes, active | Skip. Popular is not good scripts |
| [youtube-script-writer](https://github.com/rahulanand1103/youtube-script-writer), [youtube-autopilot](https://github.com/khaoss85/youtube-autopilot), [youtube-automation-agent](https://github.com/darkzOGx/youtube-automation-agent) | Script agents | The last one lists claims for a person to review | MIT / **no licence** / MIT | Mar 2025 / Dec 2025 / Dec 2026 | Skip |
| [Subscribr](https://subscribr.ai/) (paid product) | Says it runs 12 steps: research, outline, hook options, retention, tone, quality checks | Several hook options before writing, and matching the client's voice. Says nothing about checking facts | Commercial product, ideas only | Yes | **Learn.** Quality claims are the seller's own |
| [vidIQ script generator](https://vidiq.com/ai-script-generator/) | First draft from idea + audience | Asks "who is it for" first | Commercial product, ideas only | Yes | Learn |
| [YouTube: audience retention](https://support.google.com/youtube/answer/9314415?hl=en) | Official: "intro" is the share still watching after 30 seconds; it is high when the opening matches title and thumbnail | Title, thumbnail promise and hook must be made together | Guidance | Yes | **Use** |
| [YouTube: monetisation policy](https://support.google.com/youtube/answer/1311392?hl=en) | Content must not be "mass-produced, generic, repetitive" | **A risk for the whole product:** clients could lose income if all our videos look alike. Each script needs its own angle, and shapes must vary per channel | Policy | Yes | **Use** |

## Testing and models

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [EQ-Bench creative writing](https://github.com/EQ-bench/creative-writing-bench) | Compares writing in pairs, in both orders, against known judge bias | Pairs in both orders, similar length | **No licence file found: do not copy** | June 2026 | **Learn** |
| [promptfoo](https://github.com/promptfoo/promptfoo) | Runs prompts against test cases | Our own test runner is enough at first | MIT, yes | Yes, active | Skip for now |
| [DSPy](https://github.com/stanfordnlp/dspy) and [GEPA](https://github.com/gepa-ai/gepa) | Improve prompts automatically from scored examples | Useful once we have about 50 scripts with owner scores | MIT, yes | Yes, active | Later |
| [UrduMMLU](https://arxiv.org/html/2606.07167v1) (June 2026) | Urdu knowledge test. Gemini 3.5 Flash leads with about 90%; no other model is above 85% | Gemini is a strong candidate for Urdu. All models are weakest in Urdu language and literature. It tests multiple choice, **not writing** | Paper | New | **Learn** |

**Prices per million tokens, in / out (official pages, 26 Dec):** [OpenAI](https://developers.openai.com/api/docs/pricing) gpt-6.2-sol $2 / $10, gpt-6.3-astra $8 / $40, gpt-6-luna $0.10 / $0.50, web search $10 per 1,000. [Google](https://ai.google.dev/gemini-api/docs/pricing) Gemini 3.8 Flash $1.50 / $7.50 from 1 January. [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) Claude Opus 5.6 $4 / $20, Sonnet 5.6 $2 / $10.

**Do not use Gemini's Google Search tool for research.** Its [terms](https://ai.google.dev/gemini-api/terms) forbid storing or analysing the results and allow showing them only to the user who asked. Our product stores sources and turns them into a video. Gemini without that tool is fine. OpenAI's search terms must also be read before launch; we store only pages that we fetched ourselves.

## What we really recommend
1. **Trafilatura** to read pages properly.
2. **STORM's questions** and **SAFE/VeriScore/MiniCheck's way of checking**, written by us in a few hundred lines.
3. **The three-part hook** from marketingskills, story shapes in the spirit of OpenReels, and humanizer for the last English edit.
4. **A blind test to choose the writing model**, in Urdu and English separately. No public test tells us who writes the best Urdu script.

**Not found:** a good open prompt set for Urdu scripts, or a tested Urdu fact-checking model with a free licence. We must build and test the Urdu part ourselves, with a native reader.
