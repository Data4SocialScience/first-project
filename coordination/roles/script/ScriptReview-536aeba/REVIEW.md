# Five changes I would make first

**The missing step is choosing what is worth telling.** A viewer who asks how to earn online needs to picture a job they could offer. Five job titles give them vocabulary. Following one pair of shoes from a messy photo to a delivery email gives them five things they can show a shopkeeper. See [the 60-second example](EXAMPLE_SCRIPT.md).

I would keep the new research path in trial. Nobody has yet shown that the new prompts improve scripts. The first two changes protect trust. The next three give the writer better material and a reason to keep listening.

| Rank | Change and reason | Where | Effort and extra cost per video | Cheap test |
|---|---|---|---|---|
| 1 | **Keep the exact words on the page.** The current match can lose a minus sign. Also check the sentence around a quote so an author denying a claim cannot appear to endorse it. | source_gate.py 246–255, 370–380 · cards.py 49–66 | 1–2 days. $0 for exact spans. Up to 0.25¢ for bounded context once.* | Try −5 versus 5, mismatched Urdu marks and a denial with a true substring. Reject altered quotes. |
| 2 | **Count only evidence the checker accepts.** The writer can name three pages while the checker proves everything from one. A silent editorial check can also look like a pass. | research.py 171–215 · stage.py 469–481 · ear.py 116–133 | 1–2 days. $0. | Give the writer three sources and the checker one. Require human review. Break the thread reply and require an incomplete flag. |
| 3 | **Search for the proof the answer needs.** The first hit might be an advert. A second search can find the only warning and still lose it at the 40-note cutoff. | prompts.py 91–115, 174–188 · research.py 100–168 | 2–3 days. $0 with the same input and output caps. | Give eight official pages five notes each. Add a ninth page with the sole relevant warning. It must reach the writer. |
| 4 | **Choose the ending before the opener.** Decide what the viewer can explain or try by the end. Give every item a job in that answer. | stage.py 203–232, 366–399 · prompts.py 201–275 | 1 day. $0 under the same token cap. | Read two scripts with identical evidence once. Ask listeners to name the five outputs and attempt one. |
| 5 | **Edit for a Pakistani listener.** Preserve the speaker's style and meaning. Replace long mixed examples with a short example of the actual difficulty. | examples.py 31–41, 111–121, 210–219 · prompts.py 15–70 | 1–2 days plus native review. $0 under the same token cap. | Blindly compare teacher and friend on the same facts. Ask listeners where they stumbled and who did what. |

All five reuse existing steps. **Zero extra model calls and zero extra searches.** Effort is my estimate for one engineer with editorial help. *Cost uses the project's GPT-4o input rate, 1,000 extra tokens total across checks. Reallocate prompt space first. No live cost was measured. Human review time is separate.

---

## Serious findings, in order

Paths are relative to src/vp/scripting unless prefixed. Findings describe code or saved reports. Failure examples are tests I propose, not incidents I observed.

### A page match can change the meaning

src/vp/source_gate.py 246–255, 370–380 reduces quotes and pages to word sequences. A page saying “change was −5 percent” can match “change was 5 percent”. cards.py 54–57 compares numbers with the submitted quote. adapters.py 409–422 repeats the same page matcher. A second pass through that matcher cannot recover a lost sign.

Keep the current check. Also require one literal span in the saved extracted body, record its start, end and source hash, then reconstruct the quote from that span. Use fuzzy matching only to locate candidates. Reject mismatches. Give the checker nearby context for denial, attribution, table units and qualifications. Context may invalidate a quote. New support needs its own exact card. Reject ambiguous duplicates with different meanings.

check.py 69–98 lets a no_fact verdict draw numbers from any card and allows a card date as number evidence. A publication year does not prove the year of an event. Restrict exceptions to verified structural counts, literal contact details and genuine instructions. Challenge loaded questions, implied guarantees and changes of denominator. Keep the numeric and address checks. A paid seller saying a result is guaranteed never makes that promise safe. prompts.py 82–85 and cards.py 25–34 allow client assertions in marketing. Under your stated standard, require a page as well for factual client claims and block income, health and success guarantees even if supplied.

### Attribution changes hands without reconciliation

check.py 44–65 shows neither page IDs nor publisher groups to the writer. It asks for three pages anyway (prompts.py 243–251). The checker gets quotes and dates but lacks the editorial page type. check.py 130–160 saves its own card choices. research.py 171–215 uses sentence cards instead. stage.py 649–666 can change words and verdicts while leaving old citations in place. Even one editor cannot reliably count invisible publishers.

Expose short page and independence IDs, type, original speaker and scope. Keep writer references for diagnosis. Rebuild published support from exact final supported verdicts, excluding no_fact. Require each cited card to contribute. Reapply all existing page, person and limit checks after edits. Check that the words actually convey the relevant case or caution. Route omissions to review if the rewrite has been spent. Keep all sources visible in the audit view, since adapters.py 437 displays the first quote in that field.

stage.py 121–149 checks independence across collected pages, then counts card-bearing page IDs. Two surviving URLs can belong to the same outlet. Check groups again on the usable cards. src/vp/source_gate.py 27–44, 66–103 groups hosts and similar text. Different outlets rewriting one press release may still look independent. Record the original evidence behind each important claim. Two reports citing one survey are one measurement.

### A missing judgement can look clean

ear.py 116–133 returns an empty mapping on an integrity failure. thread.py 28–46 shares that path. A valid object without the required list can also look clean. research.py 138–158 turns a failed gap response into no follow-up. Track clean, flagged and incomplete separately. Validate list shapes, known IDs and coverage. On incomplete, preserve the draft and hold for review. Keep check.py 138–147's stricter treatment of missing or duplicate verdicts.

stage.py 630–648, 692–696 asks for a polish even with no marks. Only previously listener-marked and changed IDs get the final model ear check. An unmarked line can change and escape that second listen. Use the existing final slot for all changed lines in context. Where no slot remains, hold unresolved edits. Keep the full factual recheck. Never treat the earlier accepted version as clearing a later refusal (stage.py 668–696, 469–501).

### The advertised ceilings need a counter

docs/M1_BRIEF_RESEARCH_SCRIPT.md 126–130 counts nominal steps. adapters.py 92–99 can send twice per step. tests/test_best_research.py 143–155 counts six mocked reading and gap calls and twelve planned strings. src/vp/providers/m1_backend.py 257–285, 315–362 sends grouped requests, with partial visibility into actual searches. src/vp/providers/ollama.py 1496–1521 can ask again for omissions. This is no proof of an overrun. It is also no proof of a hard ceiling.

Count actual sends across the job, including retries, search-model requests and resumes. Count search tool executions separately. Reserve final checks and the existing downstream note call (adapters.py 330–332) before optional work. Enforce provider-side search limits or use a bounded search interface when counts are opaque. If the remaining budget cannot cover checks, stop. Test malformed JSON on every step, partial tool responses and resumed jobs. Assert at most 26 sends and 12 searches. Keep the existing money controls.

Using src/vp/ledger/estimate.py 19–45, 50–66, twelve search fees alone are 8.4¢ via the listed OpenRouter route, 12¢ for OpenAI or 16.8¢ for paid Gemini before rounding, model and content charges. Ten thousand extra GPT-4o input tokens cost 2.5¢. The same volume at the listed Luna rate costs 0.1¢. Measure billed tokens and rounded job spend by provider, including failed jobs. Aim for 20–40¢ and reserve against 40¢ before dispatch. Do not infer a new-stage price from the old trial.

### Research favours rank and volume

No fixed six queries will find the best material on every topic. prompts.py 91–115 requests half in the video language and half English. In English both halves are English. research.py 47–56 enforces length and exact deduplication, leaving near-duplicates and missing local coverage. Give each query a different purpose. Use the jurisdiction's language and the primary record's language where useful. Search Pakistan for local claims. A global mechanism may need no country filter.

src/vp/providers/m1_backend.py 355–362 sorts by best observed rank. Without per-query URLs there is no real interleaving. src/vp/providers/ollama.py 1442–1452, 1499–1568 stops on time, attempts or usable count. The domain counter restarts each round. src/vp/pipeline.py 4023–4035 passes known URLs. Carry publisher and origin counts across rounds. Prefer an original document, a genuinely independent check and a concrete application. Keep a seat for the best dissenting or limiting source. Log query, rank, opened or skipped, reason, usable quote and final use. Never promote a snippet to evidence.

research.py 22–33, 78–96, 100–128 takes page prefixes and sorts by kind before cutting. Five cards per page is a request. The actual limit is forty overall. A methods section or correction can fall outside 12,000 characters. Select contiguous passages around relevant headings with adjacent context inside the same budget. Validate against the full saved text. Reserve one best card per required claim, relevant exception and counterexample before filling remaining space. Give the writer a shortlist and keep all eligible evidence for checking. A platform is a strong source for what it offers, a weak source for typical outcomes. A person's account supports what that person reports.

prompts.py 174–188 chooses items before round two. research.py 162–168 and stage.py 366–375 carry those suggestions forward and already allow substitution. Make it practical by showing the writer which second-round cards cover the original gaps. Ask what would disprove the answer, whether dates cover the same period and whether a local consequence is documented. Resolve conflicts by checking definitions and original records. If unresolved, attribute both accurately or omit. Stop when all necessary claims have support and no consequential gap remains. A national total rarely helps a viewer choose between two tasks.

### The writing brief rewards a tidy list

The saved video 3 report says the thread passed twice despite a weak opening (local reports/2027-01-01_script-of-test-video-3.md 8–10). The owner liked B's conversational sound yet rejected its jumps (local reports/sheet_ear-sample/answers.txt 14–25). Fluency, coherence and interest require different tests.

| Tension | Change inside the same call |
|---|---|
| prompts.py 16–22 demands the full name every time. Lines 227–228 discourage repetition. ear.py 72–76 counts gaps. | Use the name at first mention and after a competing subject. Keep gap flags. Ask a listener to identify each pronoun. |
| prompts.py 74–85, 207–211 pushes a person, sum or mistake even for news. Lines 246–253 press for a case, limit and viewer invitation. | Lead news with the verified change. Keep the case and limit tests, flag irrelevant matches for review. Close with what remains unknown when that matters. Never invent a viewer task. |
| prompts.py 229–237, 264–275 wants all items named early and each introduced separately. | State the count and organising idea once. Give each item a distinct action. Vary the rhythm and spend more time where a decision changes. |
| prompts.py 201–214 allows six screen words. stage.py 391–394 drops a line over the language cap. | Pass the real cap into the opening prompt. Check title, spoken promise and ending together after any rewrite. |
| prompts.py 300–324 supplies two reply shapes on first look. Lines 333–346 allow a new opening while stage.py 385–399 retains the original package. | Send one schema per call. Have the existing thread reader name the answer and cite the line delivering it. Hold a mismatched title even if each sentence is true. |

Recover the old guide's local stakes only when sourced, fact followed by meaning, a complication and a restrained close (docs/guides/SCRIPT_STORYTELLING_GUIDE.md 15–19). Recover time shares from src/vp/script_styles.py 87–102. Leave its fixed three points behind. Answer early, then earn the last third with an application. For a minute, try 6 seconds to establish the question, 6 for the answer, 34 for proof, 8 for the complication and 6 for a useful ending.

### Small steps worth paying for

Three openings are requested, but stage.py 215–231 accepts a single opening without selection and silently chooses the first on an invalid index. Track these fallbacks separately. Test a single candidate, a repeated line with three titles and an out-of-range choice. Pass incomplete selection to review within the same budget.

Keep separate research, composition and independent verification. Let one writer compose the whole minute. Give it the audience, one question, answer, ordered proof, limit, ending and one voice sample. Move decisions about where each fact belongs into the existing gap and opening work. Avoid one writer call per sentence.

The least convincing spend is a full rewrite for weak taste feedback alone. stage.py 556–584 can keep a replacement on equal coverage when dullness was flagged, without measuring improvement. thread.py 28–33 drops dullness on the last look. Ask for a specific defect and check the repair against it in the existing last read. Next, test combining opening generation and provisional ranking while retaining the independent selection check on all three in the existing thread review before acceptance. Keep the current picker until equivalent coverage is demonstrated. Potential saving one send. Blind polish is the next candidate for measurement, especially repeated examples and unchanged outputs. Keep the ear and fact checks. Count useful corrections, regressions, cents and extra retries per step before removing any work. No saving is assumed.

### Urdu and English need more than shorter sentences

examples.py 31–41 risks turning a contact into a wire or circuit. Use the simplest equivalent in context. If no equivalent preserves the component, explain its job with evidence. A preference for everyday English is supported by local reports/sheet_urdu-pairs/answers.txt 55–57 and sheet_urdu-comparison/answers.txt 6–10. Those are individual judgements. examples.py 111–121 still models a leap from schooling to policy to jobs. Lines 210–219 select for topic distance. Also select for the same narrative problem, and check copying from short pairs as well as long examples.

spoken.py 3–5, 74–116 and ear.py 26–32, 55–81 are useful warnings. The prompt's 18-word maximum and the 24-word individual flag are different. Record both. Test who acts, ambiguity, breath and natural stress separately. prompts.py 48–70 leaves English friend and teacher with the same language instruction. stage.py 189–200 even removes planner tone for friend. Give each English voice a distinct task and test it blind. A teacher explains a distinction. A friend notices a snag alongside you. Neither invents experience.

### Counts can survive after meaning disappears

promise.py 27–53 counts labels. Two paraphrases can fill two slots. Lines 56–71 cannot rewrite a count to one. stage.py 587–597 flags count disagreement, but a matching label count proves little. Require a distinct action and outcome per point. Test one surviving item, a repeated item, numbers unrelated to the request and a title with a synonym. length.py 20–34 protects the ends and singleton labels ahead of other material. Preserve dependencies such as claim plus qualifier. Recompute length and completeness after polish (stage.py 404–414, 649–668). pictures.py 7–9, 66–97 correctly warns that matching words alone cannot prove a meaning. Keep that boundary for all metadata.

## How to judge quality without the owner every time

1. Freeze 24 briefs, half in each language, balanced across lists, explanations, news, comparisons, cases and offers. Include local and global topics, weak sources and contrary evidence. Hold back eight unseen briefs. Save pages, intended answer, unacceptable claims and usable evidence. Change one thing per comparison. Replay saved replies for plumbing only.
2. Retain the existing pass line of all wrong numbers and names caught, at least 95% false items caught and at most 10% true items refused (tests/script_eval/README.md 3–16). These are 120 items, 60 false. Get native review of the Urdu (planted_errors.yaml 1–10). Use tests/script_eval/real_scripts.py 209–233 for the new checker. fact_check_eval.py 130–147 uses another path. Add quote mutations, reposts, stale data, implied promises, qualifier loss and post-edit failures. Any accepted dangerous guarantee or fabricated evidence blocks release.
3. Score retrieval separately. For each required claim, did an eligible source appear, open, yield a verified card, survive the cutoff and support the final words? Count missed exceptions, unsupported local claims and wasted searches. Compare both versions on the same pages before blaming the writer.
4. Have two independent Pakistani readers per language hear randomized A/B scripts once without labels. Ask for the opening question, answer, limit and a useful next action unaided. Record where they would leave, unnatural phrases, style guess and preference including ties. A third reader resolves disagreements. Pilot target on 24 pairs: 16 outright wins, no drop in correct recall in either language, no safety regression and no cost breach. Treat this as a screening rule. Report ties and raw counts. Recheck on new topics before broad rollout.
5. Once calibrated, sample one in ten jobs plus every flagged job. The owner sees recurring disagreements only. On released Shorts compare early exits, completion and dips against similar topics and lengths. A replay can mean confusion. Never attribute retention to script alone. [YouTube retention guidance](https://support.google.com/youtube/answer/9314415?hl=en).

Saved replays and manual scoring add zero production calls or searches. Reader time is real. A future paid 24-pair comparison at the stated budget would cost $9.60–$19.20 before human time. No such run was made. All other suggestions above replace instructions within existing quotas or add local checks at $0 marginal model cost. If more input is needed, trade out examples first.

## Scope and evidence

Read-only review of the local feat/best-research checkout at 536aeba30a0e7206267b1c8c599a526f4f886a66, matching its local origin tracking ref. No remote freshness claim. I read docs/M1_BRIEF_RESEARCH_SCRIPT.md 98–148, relevant recent docs/PROGRESS.md entries 14–25, the full prompt file, research logic and selected sections of the other files and tests cited here. I sampled coordination/roles/script/HANDOVER.md 6–20 and the reports. “Local reports” means the newer sibling workspace coordination/roles/script/reports outside the checkout. The older paid comparison recorded 40¢ for that run and a short script (2026-12-31_urdu-comparison_result.md 4–8). It cannot validate this branch. The earlier CV error is documented as repaired (local video 3 report 23–26, docs/PROGRESS.md 15).

I ran file reads, Git inspection and checks on the deliverables only. I opened public pages for the example and method survey. No project tests, paid calls, video, code edits, publication or transmission of private text. Predicted failure cases and impact estimates await testing.

## What should stay

Keep the short searches, separate gap decision, saved first round and no second search when complete (research.py 47–56, 131–168 and src/vp/pipeline.py 4023–4035). Keep the writer away from long source prose, preserve exact evidence for a different company's checker, and verify the exact final title, screen text and spoken words (check.py 44–65, stage.py 360–365, adapters.py 356–422). Keep bounded repair, visible refusals and the ability to finish short. Keep the blind sheets. They already caught a problem a fluent sentence checker could miss.
