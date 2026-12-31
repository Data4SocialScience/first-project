Every picture gets its own part of the spoken words, and FLUX makes the pictures where no found one shows them.

## Why
The owner on test video 2: the picture at "picking crops" does not show it; AI-made still pictures from test video 3 on. The model was chosen with the owner's answers to a sheet of 13 pages (FLUX 3 klein best on 5 of 10 wide pages, Recraft on 2, a real picture on 2).

## What changes for a film
- Several pictures over one sentence no longer share all its words. Each one is searched, compared and checked for its own part.
- The check asks one thing more: are the words to be seen? A picture that only belongs to them counts as a hint and gives way to a better one. It never stops a film.
- After the voice, pictures next to each other may change places when that shows the words better. No search and no second payment for clips.
- The first three pictures are made for their words; elsewhere only where no found picture shows them. Each made picture passes the same check as a found one and a look for faults (hands and faces, things held or used the wrong way, writing, known people or places). One second try, then the best found picture stays. A film never stops for a made picture.
- No real person, reported event or named place is ever ordered; an order with a name or a number is not sent.
- Limits and prices are those of pull request 156. A stopped video does not pay for its pictures again. Made pictures are named as such at the check and in the record of the finished film.
- The check also says which part of a wide picture an upright cut must hold (`StockCandidate.keep`). Nothing uses it yet; Editing builds that half.

## Switch
`openai_elevenlabs_pixabay.yaml` uses `openrouter_pictures` with `black-forest-labs/flux-3-image-klein`. The two Ollama profiles stay without. **Every installation needs `uv sync` once**, because the part is new in `pyproject.toml`.

## Safety check changed (please look at this one)
`validate_profile` in `src/vp/profiles/stack_profile.py` refuses every part with artificial output in a production profile, to keep test fixtures out of real videos. It now lets one more part through, in the same way as the speaking person: only `openrouter_pictures`, only for `image_generation`, and only while the profile has `synthetic_disclosure: true`. Fixtures stay refused; there are tests for all three.

The disclosure is real in the film: a video with a made picture is marked `made_pictures`, publishing is blocked if that is not disclosed, and the mark goes to YouTube as `containsSyntheticMedia`.

## Tests
All 682 picture tests passed on `bc09d64`, among them whole films, wide and upright, with a made picture and with two pictures that changed places (the second stops with the old fault put back). 

Of 49 files of shared tests all passed but three tests that load the profile of real videos. Two reasons: my test environment was installed before the new part existed, and behind that a real fault, found by Platform's free rehearsal: the main profile did not open at all (see "Safety check changed"). Both are repaired. **The repeat on the joined version (`1069f23`, with main `c19bd10`, 157) has passed, with a fresh installation: 153 tests, among them these three, the new ones for the profile, a whole film with a made picture, and tests of 157.** The large runs were not repeated after that repair. Opened directly, the main profile stops without the repair and opens with it; the other profiles behave as before.

## Not proven
- The paid test (24 cents) used ten orders written by hand. The program's own orders, the look for faults, the repaired form of the new question and the edges for the upright cut have not had a real answer yet. The first made pictures of test video 3 should be looked at by a person.
- The new question is strict: of the answers about good pictures 8 of 14 said yes; no wrong picture passed (0 of 16).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
