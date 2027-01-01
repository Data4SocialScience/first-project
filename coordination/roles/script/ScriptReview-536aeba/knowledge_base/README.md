# Optional editorial library for a video agent

**You can skip this entire folder.** No setting, mandatory lookup, extra model call or new approval step is needed. If the brief, evidence and existing instructions are enough, continue normally. A card is useful only when it solves a specific problem. Skipping the library never skips the host's checks.

## A quick trial

For a list that sounds like five unrelated definitions, read [S1](story/cards.json). Ask whether one object can connect five distinct actions. For the [worked Urdu example](../EXAMPLE_SCRIPT.md), a pair of shoes connects photography, writing, editing, uploading and customer support. If the object feels contrived, discard the card. An agent that needs help only with a stiff sentence can go straight to [Urdu](urdu/cards.json).

## Guide for the agent

1. Start with the actual client request, language, country, style, length and any promised count. Identify one problem in the current step. If none, use nothing.
2. Use the table below as a directory. Match the meaning of the request to a card's fit or voice. Read its skip condition before using it. A related ID is a suggestion only. Prefer a direct match to a familiar favourite. If no entry fits, continue without it.
3. Use just the useful instruction inside an existing step. Keep examples as guidance for rhythm. Never add their names, facts, figures, links or invented dialogue to evidence. No library item may become a source, a quote or a fact card. Search leads need independent retrieval and page verification.
4. Preserve the chosen teacher or friend voice. Concision or curiosity can colour it only where compatible. Never silently change the client's choice. Additional voices are writing samples until the host supports them. A different company still checks all factual wording. Keep the exact-quote, promise, language, safety, length and review requirements even when an example conflicts.
5. When testing, record the entry ID, revision and specific defect it addressed in evaluation notes. Compare with the same brief without help. Discard the technique if meaning, naturalness or clarity suffers. No logging or lookup is required during normal work.

## Files and maintenance

| File | When it helps and how to select | Who maintains it and what can go wrong |
|---|---|---|
| [research/cards.json](research/cards.json) | Planning or gaps. R1 options, R2 update, R3 comparison, R4 mechanism, R5 case, R6 disputed claim. Fill query slots with public terms. Each bar separates alternatives. | Research editor tests on two unrelated subjects. Avoid fixing the answer before searching. |
| [research/PK.md](research/PK.md) | Search discovery. Match country and exact claim type. Ignore irrelevant leads. | Local researcher checks links monthly and scope on use. Retire stale leads. Institutional authority has limits. |
| [story/cards.json](story/cards.json) | After evidence. S1 shared setting, S2 update, S3 choice, S4 mechanism, S5 case, S6 denominator. Time shares total 60 seconds. | Story editor compares one-listen recall across topics. Vary the shape. Forced drama damages trust. |
| [openings/cards.json](openings/cards.json) | Opening selection. Match an available object, decision, exception, process, count or case to an answer the script can deliver. | Editor tests title and payoff together. Reject false premises and repeated openings. |
| [voices/cards.json](voices/cards.json) | Writing or polish. V1 teacher, V2 friend, V3 concise, V4 curious, V5 calm reporter, V6 warm coach. Select by client intent. | Bilingual editor compares the same notes in both voices. Avoid caricature, slang and invented personal stories. |
| [urdu/cards.json](urdu/cards.json) | A marked phrase. Match the meaning and grammar of the before example. Read the skip condition. | Two Pakistani speakers check aloud and review meaning. Keep regional variants. Never run global replacements. |
| [prompts/agent.md](prompts/agent.md) | Optional short inserts by current step. | Prompt maintainer tests existing response format and token budget. Avoid duplicating instructions. |
| [examples/mini-scripts.md](examples/mini-scripts.md) | Training or voice calibration. Match a speaking problem across different subjects. | Native editor checks both naturalness and factual drift. Retire examples that echo in output. |
| [SOURCES.md](SOURCES.md) | Human reference shelf for public methods, licences and risks. | Editor checks upstream changes before reuse. No automatic imports or runtime fetching. |

## Format, quality and cost

Version 1.0. Each UTF-8 JSON file contains an array of records with a stable unique id, prompt and skip condition. The other fields are selection hints, examples, checks, timing or cross-references. No database or embeddings required. Anyone can suggest a candidate. The listed editor reviews it with a second reader before promotion. An agent may propose a draft but cannot mark its own work approved. Keep a revision note with author, rights, test, decision and date in the next edition. These initial entries are candidates for testing, without native sign-off.

Every part adds zero calls and zero searches. Offline use costs $0. Replace lower-value prompt material within the same budget. If an insert adds 200 input tokens once, the listed GPT-4o input rate implies 0.05¢ before rounding. Skip the insert if it would crowd out evidence or a required check.

Test with a good draft needing no help, a comparison with incompatible units, a case with no outcome, a repetitive list, an ambiguous Urdu pronoun and English friend versus teacher. Expect abstention on the good draft, no unsupported ranking or outcome, distinct list outputs, a clear actor and recognizable voices. Keep only improvements with no new factual failures.

## Rights

All original library cards, examples, guides and prompts were generated for this project. Use, modify and redistribute them commercially. To the extent rights exist in this original material and can be granted, it is offered under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). External pages, project material and quotations in the separate evidence sheet keep their own rights. The public technique survey identifies source projects. No licence to third-party material is implied.
