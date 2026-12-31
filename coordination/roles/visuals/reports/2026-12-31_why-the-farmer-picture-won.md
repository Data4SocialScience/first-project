# Why the farmer picture won, and a short plan (31 December 2026)

Read free from the saved records of `job_74ace8079920` (a copy; nothing in the run was changed). Nothing is built.
My look at the 18 pictures used the saved library previews, not the seconds shown in the film.

## Cause in three sentences
1. **The program does not know which picture belongs to which half of a sentence.** The three pictures of a sentence all get the whole sentence.
2. **The check lets a picture pass that only hints at the words**, even when its own reason says that the action is not to be seen.
3. So this is not one case. It is general.

## What happened in this sentence
The sentence: in farming there can be help with choosing crops, and patients far away can talk to a doctor.

| Seconds | Heard | Shown |
|---|---|---|
| 11.2 to 13.4 | "...was talked about. For example, in farming" | farmer with the phone at his ear |
| 13.4 to 16.1 | **"help with choosing crops, and far"** | **drawing of a video call** |
| 16.1 to 18.9 | "away patients can talk to a doctor" | first a combine harvester, after the last look a blurred phone |

- **The harvester was there.** It passed the check for the third picture ("a combine harvester is visibly cutting crops"). The last look, which knows the words really heard, threw it out, because the words there are about the doctor. Nobody looked whether it fits one picture earlier.
- **Order of the ideas:** the editor planned farmer, doctor, farmer. The sentence says farmer, farmer, doctor.
- **Two meanings:** the editor understood "choosing" (idea: a farmer checks crop information on a phone; wrong: harvesting). The check understood "crop picking". Script's note says "chooses crops", but the check never gets that part of the note.
- **Searched for the two farm pictures:** farmer smartphone, crop field, farm technology, crop app, farmer phone, farm crops, and Pakistan with farmer and field. No search for harvesting. Found: 20 clips for the first farm picture, mostly harvesters, tractors, empty fields and people with phones elsewhere. The farmer on the phone got 7 of 10, the harvesters 5 (marked "another action").
- **What the check said about the farmer:** "matching the farming and remote-contact context". The field fitted the first half of the sentence and the phone the second half. Neither action is in the picture.

## All 18 pictures against the words heard over them (my own look)
- **Shows what is said (5):** 1 child and mathematics, 10 delivery, 12 robot repair (a cartoon), 17 solving a problem at a board, 18 different people together.
- **Only partly (6):** 2 and 3 child with a tablet, 4 farmer, 9 notes on a laptop, 13 personal data (German words), 16 talk in an office.
- **Does not show it (7):** 5 video call at "choosing crops", 6 blurred phone at "patients talk to a doctor", 7 a pencil sketch at "policy for new businesses", 8 writing hands at "national fund", 11 two people at a chart at "teaching the system, protecting data", 14 an encryption screen at "decisions of AI", 15 a privacy page and a judge's hammer at "old prejudice".
- Four of these seven (5, 6, 14, 15) stand on the wrong part of their sentence. The other three passed as a hint.

**In general:** in the picture trial, video 1 and video 2 the check let 136 pictures pass. 99 of them passed as "idea" (belongs to what the words mean), and in about 37 its own reason says that something is not visible (counted by a word search, so roughly).

## Plan (for any topic, no word about farmers)
1. **Every picture gets its own part of the sentence**, before the search. The editor, the comparison and the check are asked about that part; the whole sentence stays as help. Tried on this film: a simple split by length already puts 163 of 188 words (87 %) on the right picture before the voice exists. Splitting at commas is to be tried too.
2. **One more question in the check: is the action or thing of these words visible?** Yes, no, or "the words name none". A "no" makes the program look further. It never stops a film; the best picture found stays. The check also gets "does" from Script's note, so all steps use one meaning.
3. **After the voice, pictures of the same sentence may change places** when they then stand on their own words. No new search. Here: the harvester or the farmer at the crops, the video call at the doctor.

**What it cannot do:** if a library has no picture of an action (choosing crops with AI), the program still ends with the nearest one. Only made pictures or drawings help there; that stays the owner's decision. The plan also does not by itself bring more AI into the film (2 of 18).

## How it is proven
- **Free:** tests for each rule; the split measured on the saved scripts and voices of both videos; the changing of places tried on a copy of video 2; before and after of the 18 pictures.
- **Not free:** whether the model answers the new question well can only be seen with real answers. I would ask for that separately, after the free part.

**Files touched:** only ours (`direct.py`, `judge.py`, `settle.py`, `last_look.py`, `people.py`, the picture step). Not the cuts (Editing) and not `visual_story.py` (Script). **Helpful from Editing, not needed:** cuts that fall at a comma; here one falls inside "far away".
**Not before test video 2 is finished:** the new questions would make its pictures be chosen and paid again. So the work stays on a branch.
