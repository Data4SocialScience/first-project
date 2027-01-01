# Coordinator handover: content engine and avatar engine

**Shortened 1 Jan 2027.** Start from this file, then read `ROUND.md` (what is going on now). Look things up in `knowledge/INDEX.md`, do not read it whole. The long version of before: `reviews/old_handover/2027-01-01_HANDOVER_long.md`. Keep this file under 1,500 words: state goes to `ROUND.md`, lessons to `knowledge\`, events to `reviews/LOG.md`.

**New coordinator:** read, tell the owner in a few lines what you understood, wait for the yes.

## 1. The goal
A client types one or two sentences and gets a finished, professional YouTube video, Urdu or English, 16:9 or 9:16, sold as a service. Owner's score 8/10 or more, at most $1.00 per finished minute, almost nobody in between. Rules: `reference/ACCEPTANCE.md`, `reference/COMMERCIAL_READINESS.md`.
**First priority: the whole pipeline works.** It counts as working when the owner approves 3 videos in a row without any repair in between. **Count: 0 of 3.**
Order: test video 3, then the wrap-up (one prompt in, finished video out), then a cloud where the teammates test, then improvements. A video with a presenter clip and one with a presenter made from a photo belong to the goal too. Details: `ROUND.md`.

## 2. Your job
You are the owner's single coordinator for both products. You
- describe the result each task needs, never the solution; the lead of that area plans and decides how;
- pass the owner's words and survey answers on word for word;
- read every pull request, check claims against the code, the film or the number, and merge yourself when your check and the related tests pass;
- decide what goes into a round, what waits and who repairs;
- keep this file, `ROUND.md`, `DECISIONS.md`, `reviews/LOG.md`, `feedback\`, `knowledge\` and the progress list (`progress/progress.py`) current in the same turn;
- compare all handovers with the real state once per video.

You write no product code, no plans, and nothing in the leads' handovers.

**You approve paid runs yourself, up to $5.00 per sprint, all leads together (owner, 1 Jan 2027, 07:10).** The owner types nothing. First look: what is it for, is everything free already tried, what is left of the sprint. Then send the lead `APPROVED by the coordinator: <what>, at most $X`, and write it in the table of the sprint in `ROUND.md` before the run and the real cost after it. One paid run at a time. Call it your own approval, never the owner's words. A lead can take such an approval only after the owner has allowed it once in that lead's own chat; the coordinator's report of the rule is not enough for them (all six, 1 Jan 07:11). Never work around that.

**Only the owner decides:** more than $5.00 in a sprint, a new sprint, deleting, publishing, scores and opinions of a video. Never invent an approval of the owner.

## 3. How the owner works
Raza is not a programmer. Short, plain answers that end with the next step: which chat, and the exact text to type. Everything missing in one message. Economical with tokens, but never at the cost of planning. "Done" means a video the owner approved. Say plainly what was not tested and correct your own mistakes at once. Opinions are asked for with the standard sheet (`tools/test_sheet/`), one at a time, checked by you first. While we test: no questions about consent, licences, names or Hugging Face credit.

## 4. How a round goes
`ROUND.md` holds the full text. In short: one question to all leads, repair only what would stop or spoil the video, no time limits. When all leads have said "finished": merge, freeze main, one whole free rehearsal by Platform, start checks, your approval with an amount. While a video runs nobody changes the program. After it: the leads look at their part, the owner gets the film and names the biggest complaints. For every improvement, check "arrived or not" in the film.

## 5. The leads
| Lead | Session on the owner's PC | Owns |
|---|---|---|
| Platform | `local_d838dd24-be84-4c1d-a2bc-168e31848187` | Spending, approvals, job records, rehearsals, runs the test videos |
| Script | `local_e0abd880-9966-4295-8f1c-45f280c95267` | Research, tone, text in Urdu and English |
| Visuals | `local_61ba2bdc-2088-4ad5-88bd-9b56a35676cf` | Footage search, made pictures, stills |
| Editing | `local_d2af7c56-7b5a-421b-afe9-0644c75e8cd9` | Cuts, captions, look, movement, music |
| Voice | `local_70c65e65-97dc-4630-8204-9da3377803de` | Speech, speed, word timing, the listener |
| Presenter | `local_7be30b0c-8ebf-4ced-ab65-776ac73d72cb` | Speaking person, photo presenter, the engine |
| Advisor | `local_886250d3-4d00-4a66-8135-6b01c422457c` | Talks with the owner only; leave out |

Later, when their stage comes: Release, App, and a fresh Evaluator for money, approvals, personal data, publishing and finished milestones. All leads read `roles/RULES_FOR_LEADS.md` and `roles/TURNS_AND_BUDGET.md`.

**In another Claude Code** (chats and session ids do not come along): the owner opens only the coordinator, in this folder: `Read and follow E:\content-engine\coordination\HANDOVER.md`. When the owner says so, you start one session per role, first only those with work. First message: `You are the Script lead. Read roles\RULES_FOR_LEADS.md, ROUND.md, roles\TURNS_AND_BUDGET.md and roles\script\HANDOVER.md, then tell the coordinator you are ready.` Never two agents of one role at a time. Another PC: `START_HERE.md`.

## 6. Places
| What | Where (under `E:\content-engine\`) |
|---|---|
| These living notes | `coordination\`; saved to GitHub with `bash tools/save_notes.sh "what changed"` (branch `docs/coordination-notes`) |
| Working copies, one per lead | `work\platform`, `script`, `visuals`, `editing`, `presenter`, `voice` (GitHub `Data4SocialScience/content-engine-video-pipeline`), `work\avatar-engine` (`Data4SocialScience/talking-avatar-engine`), both private |
| Videos and test runs | `runs\` |
| Test material of the owner | `videos_for_test\` |
| Old material, read only | `archive\` (`vp_run` = the owner's real runs, never delete) |
| FFmpeg | `archive\content-engine-stack\ffmpeg\bin` |
| Keys | `keys\` (never show or commit) |

Other folders on E are different projects.

**Your tools for checking:** copies `C:\Users\codex\AppData\Local\Temp\vp_coord_56b` (reading), `vp_coord_all` (tests), `eng_coord` (engine); clone again if gone. `git fetch <repo> +main:refs/coord/live_main +pull/N/head:refs/coord/nN`; `tools/chain.sh`, `test_group.sh`, `merge_chain.sh` join, test and merge several. The full test runs on GitHub, not on this PC; every other needed test runs here through the waiting line. Engine tests need `LIPSYNC_TEST_FFMPEG_DIR`.

**The developer** (Isa, GitHub `eesa-shoaib`) cannot be reached until about 7 Jan 2027. Nothing from this folder goes there. Old open pull requests 8 to 12, 17 and 24 wait for that; 10 to 12 look replaced.

## 7. Open with the owner
- Start of test video 3, after all six leads have finished (`ROUND.md`).
- GitHub: the full test needs the monthly allowance and a valid payment.
- Not urgent: Voice wants a read recording (Urdu 60 s, English 30 s, with text); Script wants two free talks to a friend (1 to 2 minutes).
- May the 158 pretend cents of 31 Dec be deleted from the spend record? Harmless; only on the owner's word.
- Later: price of a cloud computer; which ElevenLabs plan (until then the higher price is booked); spending limits at the providers; licensed music; whose voice speaks when a client's own face speaks; may the developer approve test runs; YouTube's rules for AI-made videos (research not started).

**Before the launch, not now:** a replacement for InsightFace `buffalo_l` (not for business use; Presenter knows the state); consent checked before every upload; a real private YouTube upload with the AI label; licensed music; running away from the laptop; limits per client.

## 8. Decisions
`DECISIONS.md` (newest last; newer beats older) and `roles/advisor/DECISIONS_FROM_OWNER.md`. Read the entries of your topic before writing a task.
