# M1: brief, research and script

M1 ends at Approval 1: the owner reads a script and its sources and approves or sends it back.
Nothing after Approval 1 (voice, stock, presenter, edit) is touched here.

## Brief fields

`vp run` / `vp rehearse` validate the brief before creating a job, so a bad brief never reaches a
provider. Code: [src/vp/brief.py](../src/vp/brief.py).

| Field | Notes |
|---|---|
| `topic` | required |
| `language` | `ur` or `en` (default `ur`) |
| `format` | `long_form` (16:9) or `shorts` (9:16) |
| `target_duration_s` | 5 to 900 s; shorts at most 180 s |
| `speaking_style` | `teacher` (without it) or `friend`: how the voice speaks, beside the kind of video. `friend` needs `VP_SCRIPT_STAGE=new` |
| `script_style` | `news`, `explainer` or `marketing`. Optional: a brief without it keeps the old behaviour (Urdu news guide for Urdu, none for English) |
| `presenter` | `off` (default), `footage` or `photo`. `off` together with a `lipsync` request is rejected |
| `audience_region` | news: needed for the viewer-impact beat (warns when missing) |
| `topic_en` | optional English search phrase for a non-English topic |
| `offer_facts`, `cta` | marketing: `offer_facts` required; `cta` is the single closing action |
| `music_mood` | optional, free text up to 40 characters |

`style` still means the edit look (`config/style_profiles/`). When it is omitted, `script_style` picks a
default: news uses `task15_news`; explainer and marketing use `fast_explainer`.

## Script styles

Guides live in `config/style_guides/script_<style>_<lang>.md` (six files). Each states the hook in the
first 5 seconds, the beats and the ending. News is the storytelling guide promoted from
[docs/guides/SCRIPT_STORYTELLING_GUIDE.md](guides/SCRIPT_STORYTELLING_GUIDE.md) (the draft stays as the
owner's source). The loader and the outline beats are in [src/vp/script_styles.py](../src/vp/script_styles.py);
the prompt is built in [src/vp/providers/ollama.py](../src/vp/providers/ollama.py).

- News: hook, stakes, three beats (fact, meaning, consequence), turn, close. The outline omits
  `audience_impact` when sources do not state a local or household effect.
- Explainer: the viewer's question, a one-sentence short answer, three steps, takeaway. The outline
  omits the everyday example when the excerpts give none.
- Marketing: the viewer's problem, the offer, three benefits (offer fact first), call to action. Only
  the supplied `offer_facts` may be stated as fact; they are the research sources (`src_offer_N`,
  publisher `owner_brief`) and no web search runs, including during evidence repair.

Prompt versions are `<style>_<lang>_v3`, so cached scripts for old briefs are not reused. The script
adapter accepts a segment `kind` (`hook`, `narration`, `cta`, `chapter`) and shows it in Approval 1. Each segment also carries 4-6 `visuals`: short plain-noun camera search hints, best first. Visuals are never spoken and never enter narration text, character counts or TTS.
Evidence review compares every spoken sentence with the saved sources, questions included; see "Fact
check" below. After the A4 rewrite, leftover unsupported clauses are stripped from the script before fail-closed.

## Research (when `script_style` is set)

- Queries: English and script-language, plus region and fact-check angles (`expanded_research_queries`).
  Explainer queries ask how the topic works; they do not add a local-impact search.
- Each publisher is capped at two fetched pages so one site cannot fill the source list.
  A second page with the same wire body is dropped as well.
- News and explainer stop before the script when fewer than two independent sources
  remain. Two pages from one publisher, or two outlets sharing one wire body, count
  as one source. A time-sensitive brief also needs a confirmed page or search-hit
  date on each of those sources. The failure is `not enough sourced material`.
  Marketing still uses `offer_facts` only and does not need two web sources.
- Claims are extracted from those sources before the script call. The script may
  use only those claims, and each spoken sentence carries a claim id. A claim id
  says where the writer got a fact. It is not proof. Evidence review does not
  search again for the fact, and marketing evidence review does not attach a web
  search tool.
- The script stage aims at 90 percent of the existing character cap. If the
  script is still over the cap, one shorten-only rewrite runs. There is no
  second shorten. A short draft gets one length repair that may only expand a
  claim already in the script and the excerpts. An English script that ends
  mid-sentence fails closed, and that failure does not start another repair.
- Dates: a confirmed date comes from the fetched page, then the search hit. A date found only in the
  URL stays `inferred_publication_date` and is never shown as confirmed.
- `research_summary` (in the research artifact and Approval 1) lists queries, distinct domains and how
  many sources have a confirmed date, a URL-only date or no date. Approval 1 also lists
  single-source factual claims (not for marketing).

## Fact check

A sentence passes only when a saved source says the same thing.

1. Free checks first (`src/vp/source_gate.py`). They can only refuse: no claim id or an unknown one, or a
   marketing figure or link that is not in the cited offer fact.
2. The text model compares every remaining sentence with the saved pages, or with the client's
   `offer_facts` for marketing. This includes uncited sentences and sentences the writer marked as opinion.
   The spoken `text` decides what is checked, not the writer's `sentences` list.
3. Code checks the reply. A `supported` verdict needs a cited source, a quote that is really in that
   source, and no number the source lacks. An `opinion` verdict with an unsourced number is refused too.
   A web address in any line must be in the sources or in the brief's `cta`. In marketing, and in every
   closing line, a guarantee, discount, refund, approval, proof or "free" must be in the client's facts.
   The closing line may also use the brief's `cta` and any phone number. Code never improves a verdict.

An unreadable or incomplete reply stops the run. The model call goes through the spend record like every
other text call. On `gpt-4o` one check of a 90 s news script cost 4 to 7 cents (12 Dec 2026).

Known limits: code knows a promise only by the words in `_PROMISES` (`src/vp/source_gate.py`, English and
Urdu) and cannot read an address spelled in Urdu letters; both are then left to the model. The model's own
judgement is not measured yet.

## New script stage (switched off)

`src/vp/scripting/` will replace the script stage above (owner decision, 27 Dec 2026). It runs only when the
operator sets `VP_SCRIPT_STAGE=new`. Unset or `old` keeps the stage above. A brief cannot switch it on, and a
supplied recording always takes its own path.

A stopped job goes on only in the way it began with, unless it already waits at approval 1 or later. With the other setting
`vp resume` refuses before anything is paid and names the setting it needs.

It needs `VP_M1_PROVIDER=openai` or `gemini` and the keys of **both**: one company writes, the other checks.
`VP_M1_MODEL` must be unset, because it names one model for every company.

1. `script_stage_plan`: audience, promise, 3 to 8 research questions from the client's full request, and up to 6
   searches as a person types them (at most 10 words; a paragraph is dropped). The normal research stage makes these
   searches and reads up to 12 pages: the best page of each search first, at most 3 of one publisher.
   `script_stage_gaps` then reads every page, says what kind it is (official, study, news, own account, blog, trade,
   or about something else) and what the script still lacks (a real person, a figure, what goes wrong), and names up to
   6 more searches. A second research round makes them and reads up to 8 new pages. Nothing missing: no second round.
   Marketing, and a plan saved before 1 January 2027, search for the questions as before.
2. `script_stage`: fact cards with exact quotes (a card whose quote is not on the page is dropped), three openings,
   the whole script as speech, a check of title, opening text and every sentence by the other company, at most two
   repair rounds, and a read-aloud edit; what fails the check in it goes back. In Urdu, code (`scripting/ear.py`) and
   the checking model first mark sentences that sound written, and the edit says those anew. What is still marked is said
   anew up to two more times (only the marked sentences, with the reason, also when the fact check refused the new words),
   and every round is fact-checked. Then a person is asked. A sentence nobody touched that the check refuses late no
   longer costs the better sentences; it waits for a person as before.
3. `script_stage_evidence`: no model. Every exact sentence needs its own verdict, and every quote must be on the saved
   page. Anything else stops the run.
4. The editorial review and approval 1 stay as they are, with one exception: marked sentences (`for_readers`) wait at
   approval 1 for a person, also in a test video. `vp approve` and `vp resume` go on from there. A **test video** goes on
   by itself when all marks are about the sound only (`style_only`), and lists those sentences in its report (owner,
   1 January 2027: "Yes, let them go on"). Nobody's approval is written down for it. Any other mark still waits, and so
   does a ready script (below) whose "final" was given for another text.

At most 39 model calls in Urdu, 34 in English, up to three of them for the thread (a second model reads the whole script, the writer writes it once more where a viewer gets lost, and the end is read again; what still jumps waits for a person at approval 1, whoever called the text final), one of them only when too few notes could be used and one only when a promised number of things is not complete (the last one notes who and what each sentence shows, for the picture search) and one search, plus one repeat for each reply that is not JSON.

**A script is one piece** (since 2 January 2027, after four texts that were right and flat). Each opening comes with
its `line`, the one idea that runs to the end. The writer tells the whole script in one go (`told`) and only then cuts it into
parts of one to three sentences. It sees the text of test video 3, the one the owner liked best (`examples.LIKED_TEXT`), unless the
topic is the same. The first look also asks which sentences could change places, where the viewer sees a moment of their own
day, and where something turns. After the fact check, which changes single sentences, `as_one_piece` looks at the whole again. Where a
viewer gets lost, or most sentences say the words of the one before (`ear.repeated`, more than 4 of 10), the script is told once more;
the new one is taken only when all its facts pass and it is no worse to follow. That is at most six calls. Repetition, a missing
scene or a missing turn help the writer and never stop a video; the marks that stop one are as strict as before.

**A storyteller** (since 2 January 2027). `STORYTELLER` in `scripting/adapters.py` is one line with
the name of a stronger model, `google/gemini-4-carbon` since the owner chose it that day from two texts about solar panels, or empty: then everything above holds.
A technical topic is explained so that the viewer can explain it afterwards (`HOW_IT_WORKS`); humour serves that and never takes its place. `VP_STORYTELLER` sets it for one run. With it, that model
writes three openings, each from a surprise and with the cards that its one idea needs (`Idea.needs`), tells two of them to the end from
those cards only (`first_draft.py`; the fact check still reads every card), and the checker's company picks the livelier one that keeps its title. A
wide request becomes one idea, and the title names that idea. `STORY_REPAIRS` (a line of its own, because `text_model` also drives the shot list, the editor and the title) then only cuts: it answers with sentence numbers and code puts the words in, so nothing is changed. It
also names the images, jokes and turns (`Sentence.keep`). A question at the beginning of a part is its bridge and is kept like a joke. The fact check is the same and as strict. What it refuses
the storyteller mends itself (`MEND`): only the refused words, the rest letter by letter. Where a part goes, or
the image in it, the storyteller tells the whole once more; that text passes the same check or is not taken. A text that is too long is told
shorter (once before the check, once after the whole); what has to be cut all the same is named in the messages. When the finished script does not keep its title,
it gets another one, which passes the fact check and the thread reader or is not taken. The polish touches
only what is marked, may not lose what is in `keep`, and may not put "a special part" where a name stood. Words that were said anew in all rounds
and are still marked give way to the told ones, which are checked again. The marks are the same, and a person still sees them. Never
a model of the checker's company; one without a price stops before anything is paid. At most 9 calls of the storyteller and 47 in all, 52 with the
better research. In the first real run one call of the storyteller cost about 2 cents.

**The subject is not the client.** When the client gave no facts about themselves, the checker is told so, for every subject
(`NOT_THE_CLIENT`). A statement about the client without a fact from the client is refused as before.

**Several promised things ("five ways to ...")** are told and not counted off (owner, 1 January 2027). The title says the number;
the voice need not. Each thing begins with what somebody does, and what was just said leads to it only where it truly does.
`promise.like_a_list` marks what code can tell is a list: two things that begin with "third way", or three that begin with a
question or with the same word, or three that each say "but". The marks go to the writer with the first look at the thread (no extra call) and to the polish;
what is still marked waits for a person at approval 1. The thread reader says where a listener would not notice that another
thing begins. A warning may frame the video only when the viewer hears right after the opening what the video gives. The writer gets a model text of its own for this (`examples.LIST_TEXTS`, not yet judged by an Urdu speaker).

With the better research (every news and explainer job since 1 January 2027) it is at most 44 calls in Urdu, 39 in
English (each once more when the reply is not JSON), and at most 12 searches: up to three calls read the first pages, one looks for gaps, up to two read the new
pages; they take the place of the one or two calls that made the notes before.

A script can be read before its video starts: `VP_READY_SCRIPT=<file>` (`scripting/ready.py`) hands in a finished
script with its research and the text of every page. The job copies them, searches and writes nothing, and refuses a
file for another topic, language, style, region or length, or with a changed page. Step 3 and everything after it stay.

**The Script lead's "final"** (owner, 1 January 2027: "Once a lead finalizes a response, there's no need to reassess
it"). `uv run python -m vp.scripting.final <file>` shows the marks and changes nothing; the Script lead adds `--by "Script lead"`. That is
saved in the file for exactly this title, opening text, sentences and marks; after any change it does not count. With
it a **test video** goes on at approval 1 although sentences are marked for their sound. The approval is then written
down as the Script lead's (`lead_final`), never as the owner's, and the video can never be published. It does not count
for a mark about anything else (a sentence the fact check refused late, a promised number, one publisher for every
fact, a thread that jumps, a question nobody answered), and not for a client's video. A file from before this change
does not say what its marks are about, so it waits. A sentence without a fitting source still stops the run in step 3.

A saved line can hold several spoken thoughts. Besides the note of the whole line (`picture`) it then holds one for
each thought (`pictures`, with `text`; the texts joined by single spaces are the line), made in the same call. Code
splits the line, the model only fills the notes in. Where a thought compares or jokes, `does` and `topic_here` name the
real subject and the comparison stands in `things`. `first_picture` is one thing that really happens and that a camera
can film without anybody reading.

At most 40 notes go to the writer, taken in turns from every page, so that one long page cannot push out the only
warning. A quote must hold whole numbers: "5 percent" is no quote from "3.5 percent" or "-5 percent". The checker also
sees the words beside each quote, only to notice that the page denies it. When a second model gives no usable answer
about the thread or the sound, that is no "nothing found": a person decides at approval 1.

A page's year counts, also when only its text says it. A number from a page three years old or older is refused unless
the sentence says the year, and so is what a person did there. A script that is too long goes back to the writer in the one rewrite; what still does not
fit is cut, and the sentences about one real person go together or stay together.

The script must use what was found. Code compares the finished text with the notes: fewer than three pages used, or a
real person or a limit in the strong notes and none in the text, and the writer writes it once more, together with what
the reader of the thread marked (never a second extra call). The same reader also names, in the same call, up to three
places where a viewer would swipe away; they help that one rewrite and never stop a video. When every fact in the script still comes from one publisher, a person
decides at approval 1.

Too long: the least important sentences go. Too little material: the video gets shorter. Approval 1 compares the
script with the length that was asked, so a person sees this before the voice is paid. The voice may then be up to 15% shorter than the script promises, and never more than 15% longer than
what was asked. Fewer than two independent sources still stops a news or explainer job. Up to 5 minutes.

The checked opening text goes to the editor as a graphic on the first scene (at most 6 words in English, 5 in Urdu).
Without Chrome or Edge it is left out, with a warning. Bold and other writing
marks of a model (`**`, `__`, backticks) are taken away when the answer comes in, and again before anything is
drawn, captioned or spoken, so a script that was saved with them needs no new script and no new voice. Numbers, lists and chapter labels are not sent yet.

Tests use saved pages and replies written by hand. No real model has run it yet.

`strict_checks: false` relaxes only length checks. A sentence the fact check refused always stops the run.

## Offline proof

`tests/test_m1_offline_approval1.py` runs `examples/m1/{news_urdu,explainer_english,marketing_english}.yaml`
through the fake pipeline to Approval 1 and checks the style guide and prompt version reach the script
stage. `tests/test_m1_script_styles.py` and `tests/test_m1_research.py` use recorded fixtures only.

## Text provider

Research, script, script review, evidence review, shot planning, and metadata use one text provider.

```bash
export VP_M1_PROVIDER=ollama   # or gemini, openai (openapi is accepted), openrouter
export VP_M1_MODEL=            # optional; unset uses the default below
```

| Provider | Key | Default model |
|---|---|---|
| ollama | `OLLAMA_API_KEY` | profile model `gemma4:31b` |
| gemini | `GEMINI_API_KEY` | `gemini-3.5-flash-lite` |
| openai | `OPENAI_API_KEY` | `gpt-4o` (OpenAI stops it on 14 January 2027) |
| openrouter | `OPENROUTER_API_KEY` | none: `text_model` in the profile names it, and it needs a price in `estimate.py` |

When `VP_M1_PROVIDER` is unset, Ollama stays selected if its key is set, including on a machine that also has Gemini or OpenAI keys. Gemini is used only when the Ollama key is absent and `GEMINI_API_KEY` is set; otherwise OpenAI. A 402 or other failure does not switch providers. Set `VP_M1_PROVIDER` and resume.

Gemini and OpenAI research call that provider's web search. They do not download arbitrary article URLs. A date is confirmed only when the tool result includes one. Gemini calls are stored at 0 minor because the response has no invoice amount. OpenAI ledger rows use token counts from the response when those fields are present. A missing usage field is not turned into a made-up bill.

`vp run` and `vp resume` print `Text model:` for the Ollama profile before any provider call.

## Live proof (owner step)

The live profile needs a run approval written by the owner (the budget gate), so these steps are yours.
The three jobs below were created with `vp run` and are waiting; they make no provider calls until
the approval file exists. Ollama Cloud is recorded at $0, and nothing before Approval 1 uses ElevenLabs
or Pixabay.

```bash
export VP_RUN_APPROVALS_DIR="$PWD/work/m1-live/run_approvals"
mkdir -p "$VP_RUN_APPROVALS_DIR"
# For each job id (printed by `vp run`), write the approval file shown in its output, then:
VP_NETWORK_POLICY=allow_listed uv run vp resume <job_id>      # stops at Approval 1
uv run vp approvals show <job_id> approval1                  # read the script, sources, coverage
```

Create a fresh job with `uv run vp run examples/m1/<brief>.yaml --work-dir work/m1-live/<name>
--db-url sqlite:///$PWD/work/m1-live/<name>/jobs.db`. Approve or send back with `vp approve` only after reading.
