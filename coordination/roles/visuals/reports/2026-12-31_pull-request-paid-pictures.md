A repair before test video 3, found by Platform's free rehearsal on `dd8bfc2`.

## What was wrong
A paid made picture was found again only by the exact text of its order. When a video stops during the picture search and goes on, the search can end a little differently; then all orders are worded anew. For the program these were new pictures: at the limit of 12 orders nothing came, below it they would have been paid again. In the rehearsal 12 pictures were paid and none reached the film.

A second fault in the same place, also for a video that never stops: when the very first order of a round got lost (a slow service, for example), none of the others was sent.

## What changes
- A paid picture belongs to its video, its shot, its spoken words and its try (before or after the voice). How the order is worded no longer matters.
- Paid pictures come before any new order, so no limit and no refusal keeps them away.
- After a first new order without a picture, one more is tried; when it works, the others follow. After two in a row the rest is not sent, so a refusal is still not repeated for all.

The limits of pull request 156 are unchanged. Only `src/vp/providers/made_pictures.py`, `src/vp/visuals/made.py` and `tests/test_made_pictures.py`. No `uv sync`.

## Tests
- `30e754d` (this version): the 57 tests of made pictures and their limits passed. New ones: 12 paid pictures all come back at the limit with other orders and with unpaid shots before them, nothing is sent again; one lost order does not cost the others; a refusal is sent twice at most.
- `9c0c89b` (the commit before): 189 tests, 186 passed, among them the whole film with a made picture and the tests of picture direction, words and questions. Three new tests failed; two because of a stand-in, one showed that "is it paid" also read the memory of the process. `30e754d` corrects that. The long film test was not repeated after it.
- Platform's free run with two stops on `30e754d` (1 January, 00:09 to 00:18): **the repair worked, but the run as a whole did not pass yet.** 12 pictures were paid before the first stop and none after it; the first three pictures of the film are made ones. The run then stopped at the preview check (8.63 s without a change, at most 8). That is pictures 10 and 11, two stand-in library films with the same content, not a made picture. Platform has corrected its material. **Please merge only after its repeat has passed.**
- GitHub's own checks do not start because of the account payment.

## Known and left for after the video
- When the new answer leaves out a shot completely, its paid picture does not come back.
- When a picture comes back, the record of the film names the new wording of its order, not the one it was made from.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
