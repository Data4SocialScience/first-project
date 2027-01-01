# The round for the next video (one shared page, only the coordinator writes here)

**Goal now: test video 3** (teacher style in spoken Urdu, best research, AI-made opening pictures, softer look, holds the audience). Test video 2 is finished; its part of this page: `reviews/old_handover/2027-01-01_ROUND_long.md`.

**START RULE for video 3 (owner, 1 Jan, about 03:00):** "So when the script is ready, then ask all the agents if they are ready or they are up to something. So make sure that all agents are have finished what they are doing. Don't start when they are in between, and then first they are finished with their tasks, then go for video 3." So: the video now waits for everything that a lead has already begun, not only for Script. Nobody begins anything new. When Script is ready, the coordinator asks each of the six leads "finished, or in the middle of something?" and writes the answers here. Only after six times "finished": merge, one whole rehearsal, start checks, the coordinator's approval with an amount.

| Lead | Finished? |
|---|---|
| Script | not yet: first text (34 cents) and second text (20 cents) work from start to end but are not good enough; repaired in 170 `8c86eac`, joined; third text (14 cents): no false fact, but eight sentences sound written and YouTube is never named; causes repaired in 170 `6e61f7f`. Script corrected the text by hand (10 sentences, 64 s); the owner reads it, then only the real checks run on it |
| Visuals | **finished** (04:55), 171 |
| Editing | **finished** (05:00), 172 |
| Voice | **finished** (03:00) |
| Presenter | **finished** (03:10); engine PR 11, then 163 after the video; 12 and 168 are drafts |
| Platform | **finished** (05:50): whole free film with a ready script passed on the joined version 24a0775 (pull request 173), 91 % of the time the picture belongs to its sentence. Last rehearsal (about 20 minutes, whole PC) needs the final text and final version |

**State, 1 Jan 09:00: test video 3 is made anew (owner: "i want video three with script repair.. and with best research..").** The first run (`runs/test-video-3/20270101-020745`) stays stopped before the voice. **Main is `6a00f2d`** (pull request 173 = 167, 169, 170, 171, 172; GitHub's full test green on exactly this version, 1 h 51 min), engine `c95296f`; `work/platform` stands on it. The sprint counts in the program since 08:55. **Waits for the owner:** (1) the corrected text, in Script's chat; (2) the sentence that lets the coordinator approve, in Script's and Platform's chats. **Then:** Script's real checks (about $0.05) give the file; Platform builds the money rule; both join 170 `6e61f7f` (joined locally as `d1a1c06`, not in main); one full test on GitHub, merge; all six leads "finished"; last rehearsal; start checks; approval with an amount. If the owner only answers about the text, the old way still works: the owner's own start sentence in Platform's chat. Text corrected by hand, so video 3 does not count for the three in a row (0 of 3). Topic: `feedback/2026-12-31_topic-video-3.md`; style teacher `feedback/2027-01-01_three-texts.md`. After the video: Presenter's engine PR 11 and pipeline 163.

**Money rule since 1 Jan 2027, 07:10 (owner): the coordinator approves paid runs, up to $5.00 per sprint; the owner types nothing.** Above that only the owner. A sprint is one round for one test video, until the owner has watched it and the next round begins; only the owner's word begins a new one. The program counts sprint 1 since 1 Jan 08:55 (the owner's message of 02:05 written down; $0.85 of $4.00 booked, same as the table). It still stops at $4.00 and asks for the owner's words until Platform's change is in; until then the smaller limit holds.

| Sprint 1 (test video 3) | Approved by | At most | Real |
|---|---|---|---|
| First run of video 3, stopped before the voice | owner | $1.90 | $0.17 |
| First text with best research | owner | $0.60 | $0.34 |
| Second text | owner | $0.40 | $0.20 |
| Third text, writing only | owner | $0.35 | $0.14 |
| **Together** | | **$5.00** | **$0.85** |

A lead can take such an approval only after the owner has allowed it once in that lead's own chat; the coordinator's report of the rule is not enough for them (all six, 1 Jan 07:11). Allowed so far: nobody. Needed now: Platform (builds it into the program) and Script (checks of the corrected text, about $0.05, at most $0.15). Presenter wants the owner's own sentence for each photo test, also after that. The others have no paid run planned.

## How a round works (owner, 31 Dec 2026)
1. The coordinator asks all leads once: "Is there anything that would stop the next video or clearly spoil it?" (Not asked this time: the leads answered it today.)
2. Only leads with such a fault repair it. **There is no time limit: nobody rushes, the others wait.** Everything else is written down for later, not built.
3. Then the program is frozen, one rehearsal, and the coordinator approves the start with an amount.
4. If the video fails: what happened, why, who repairs it and what is open stand on this page. Only the lead who repairs gets a message. The repair gets a short test, then the same video goes on.
5. After the video the owner names the three biggest complaints. They stand here in the owner's own words, and only those are repaired next.

The coordinator decides what goes in, what waits and who repairs. The owner is asked about money, the opinion of a video, deleting, publishing, and the face or voice of a real person.

## Waits until after the video (nobody starts these)
- **Leads, shorter notes and knowledge book (owner, 31 Dec):** the coordinator's part is done (1 Jan): `knowledge/INDEX.md` holds the form. After video 3 each lead moves its own lessons into a page of its own there and shortens its handover to at most about 1,500 words. The long version is kept in `reviews/old_handover/`; nothing is deleted.
- **Script, tone (owner's decision, 31 Dec):** a choice of its own beside the kind of video: teacher, friendly conversation, and one that suits marketing. No style is switched off.
- **Script, kinds of video:** marketing also researches the market and the viewer's problem (product claims only from the client); a news video made from one sentence should count as current, with dated sources; the program could work out the kind from the sentence.
- **Script, answers to the comparison sheet** (`roles/script/reports/sheet_urdu-comparison/answers.txt`, key is open now): in the owner's words "no one would say 'barqi ro' instead use electric current", "'Dhati rabtay' is not understandable, better word would be electric circuit or metallic wire" (the second stands in the new text too); washing-hands text: yes, it stays; length of the scripts.
- **Editing:** no opening text when the first picture has a face in the middle; second picture up to 3 seconds late in the news style; lighter caption line (E24); quick packing (E22); style sheet (E23).
- **Figures on the screen (Platform's idea, 1 Jan):** strong figures are only heard and stand in the captions; showing them large needs a mark from the fact check. For Editing and Script.
- **Visuals:** `roles/visuals/AFTER_VIDEO_3.md`. **Editing, styles:** planned visual hook, two and three windows (the program often finds "no room" for them), stills that clearly move. **Presenter:** engine PR 11, then pipeline 163, then the smiling photo, then video with Zeeshan; photo test (the owner gave portraits on 31 Dec; Presenter prepares it free, changes nothing in the program).

## Material asked from the owner (nothing waits for it before video 2)
- Voice: one Urdu recording, 60 seconds, read aloud, with two or three numbers and a few English words, together with its text; the same in English, 30 seconds. Decides whether captions fit a client's own recording.
- Script: two Urdu recordings, 1 to 2 minutes, somebody explains an everyday thing to a friend, free, not read. Decides how the "friendly conversation" tone sounds. The speaker agrees to that use.
- Editing, Visuals, Platform: nothing. Presenter: works on the photo test.

## For later discussion (owner, 31 Dec; nobody starts this)
- **Editing: a list of everything that can be done with a video** (cuts, windows, text, movement, sound), and **how a marketing video differs** from an explainer. Today marketing has its own script structure and no web research; a tone and an editing style of its own are missing.

## The way to "the pipeline works" (owner's order, 31 Dec: this comes first)
One prompt in, finished video out, with found clips, the presenter clip, and a still picture that becomes a presenter. **Counted as working when three videos in a row are approved by the owner without any editing. Count today: 0 of 3.**
1. DONE 31 Dec: test video 2 finished (no presenter). The owner's complaints: `feedback/2026-12-31_test-video-2.md`; every improvement is checked in the film of video 3 ("arrived or not").
2. The owner's complaints about it repaired; the owner chooses text and look from samples.
3. Test video 3 with these changes (no presenter): is it better, and does everything promised arrive?
4. A video with the presenter clip (Zeeshan); beside it the photo test (portrait becomes a speaking person).
5. A video with the presenter made from a photo.
6. Three videos in a row, started with one prompt each, no repair in between. Any repair sets the count back to 0.

## After test video 3: one prompt, one finished video, then the cloud (owner, 31 Dec, about 18:35)
Owner, word for word: "So record it that after the third video run, we will first wrap up the into a pipeline, meaning a prompt will be given and the system will work automatically and the final video would be generated. [...] So this then we will keep enhancing everything. And this is the point for end-to-end video pipeline completion. And I will deploy that on a cloud where my teammates will also start testing with it. Does this make sense? Or is it too early?"

**Decided by the owner:** after test video 3 no new improvements first; first the wrap-up: a prompt goes in, the finished video comes out, nobody does anything in between. Improvements go on afterwards, on top of it.

**Order proposed by the coordinator (31 Dec), the owner may change it:**
1. Test video 3.
2. Wrap-up on the owner's PC: one start for everything, no lead watching, clear message when something stops, goes on by itself where it safely can.
3. The same on a cloud computer: one video there without repair. Then the teammates start testing.
4. Improvements from the owner's list, one round at a time, while the teammates test the last good version.
The owner's rule "3 videos in a row approved without any editing" stays the proof that the pipeline works; videos made by the wrapped-up pipeline count for it.

**What the cloud needs and we do not have yet (nobody starts before the wrap-up):** a page or form for the prompt with a login; keys kept safely on the server; ONE spend record for everybody (today it is a file on one computer, so two computers would allow two times the daily limit); a limit per person and video; one record of clips already shown; videos waiting in a line; the program outside Windows or a Windows server. A server costs money each month: the owner's decision, with a price first.


**Topic of test video 3 (owner, 31 Dec 22:46):** آنلائن پیسے کمانے کے پانچ طریقے (`feedback/2026-12-31_topic-video-3.md`)
