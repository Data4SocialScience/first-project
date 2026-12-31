A small repair before test video 3 ("five ways to earn money online").

## What was wrong
Orders for made pictures may not hold a name or a number. The check took every capital letter inside a sentence for a name, so "T-shirt", "TV" or "LED" made an order unusable. Such a shot silently got no made picture and no second try, also in the opening.

## What changes
- `T`, `TV`, `LED`, `LCD`, `USB` and `V` (V-neck) are no names. Names of people, companies, languages, countries and towns are refused as before.
- An order with a name or a number is written once more, and the model hears why. Nothing is paid for a refused order, and it stands in the record ("not ordered"). There are still two tries in all.
- When a film counts several ways, things or steps, the picture editor and the orders for made pictures are told to make each one look different: what is made, sold, taught or done, not a person at a device every time.
- Made pictures show no banknotes, coins or bank cards. They carry numbers and faces, so the check would refuse them after they are paid for. Found pictures are not touched by this.

Only `src/vp/visuals/made.py`, `src/vp/visuals/direct.py` and `tests/test_made_pictures.py`. No new part, no `uv sync`.

## Tests
145 tests passed on `3e43849`: made pictures, picture direction, words of each picture, and the profile of real videos. The long tests of a whole film were not repeated, because the film itself is not touched. It joins with main `6aabdfd` (160) without conflict; that combination was not tested. GitHub's own checks do not start because of the account payment.

## Not proven
Whether the models follow the new wording. No paid question was asked; test video 3 is the first real try.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
