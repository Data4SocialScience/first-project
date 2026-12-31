# The second sentence waits for its picture (finding and proposal, 31 Dec)
Asked by the coordinator. Read from saved plans only; nothing was run, nothing in the program is changed. Tool: `roles/editing/scripts/open.py <plan folders>`.

## Finding
- Platform's film without a person (`rehearsal-video2`) has exactly the same cuts at the start as Presenter's (`rehearsal-person-b36d5bf-zeeshan-new-way`): sentence 2 begins at 3.23 s, its picture comes at 6.09 s, 2.9 s late. So the person is not the cause.
- It was there before 147 too: the same film on `5c3a8ce` is 2.86 s late without a person and 3.23 s late with one.

## Cause
Each group of sentences ("beat") gets three pictures (`SHOTS_PER_BEAT = 3`, `visual_story.py`), chosen before the voice exists. The news style shows every picture for at least 2 s. Three pictures need about 6.1 s, but the opening sentence is spoken in 3.2 s. The third opening picture (4.1 to 6.1 s) therefore lies wholly over sentence 2. `fit_beats_to_speech` takes pictures out only when the WHOLE film is too short, never for one short beat.

## How many seconds in general (news style)
- Opening beat spoken in L seconds: the next picture is about 6.1 - L seconds late. L = 3.2 -> 2.9 s; L = 5 -> about 1 s; from about 6.1 s on: nothing.
- Saved films: short opening sentence (3.2 s): 2.6 to 3.2 s late in all six saved plans (all of the same script). Long opening (video 1, 13.7 s): not late.
- The new way of writing scripts opens with one short sentence, so expect this in most new films, test video 2 included.
- The other direction: in the older film (`cc6e9bf`) the first beat holds two sentences and the first lasts 7.0 s. The first cut must come within 3.5 s, so the picture of sentence 2 comes 3.6 s too EARLY.
- The same cause at the end: a short last sentence gets three pictures, so its first picture comes 1.7 s early in both new rehearsals.

## Proposal (after test video 2, small, only `visual_story.py`, my file)
When the voice is there, give the OPENING beat only as many pictures as its speech can hold: under about 4 s one, under about 6 s two, otherwise three; take out the medium one first, then the close one. Same rule for the last beat. Then sentence 2 gets its picture at about 3.2 s, and the first change still comes before 3.5 s.
- Cost: none. One or two found clips stay unused.
- To prove: rhythm check, first change within 3.5 s, both formats, person in the opening, films of 60 s and 20 minutes; the first 15 s compared by eye, old and new.
- Open: one picture for 3.2 s is a calmer start than today's changes at 2.0 and 4.1 s. If that looks too calm, a jump closer inside the first picture can bring the change back.
- NOT part of it: the long first sentence of `cc6e9bf`. It needs a second picture of the same sentence and is a separate, smaller step.
