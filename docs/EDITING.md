# EDITING.md — edit plan, timeline schema, features, golden edit

The edit pipeline is: **edit plan → deterministic compiler → timeline v1 →
renderer**. The timeline is the canonical record; renderers only consume a
frozen timeline version.

## Schemas

- Edit plan (`vp/domain/edit_plan.py`): per-scene source policy, style
  profile hash, captions/audio plans, owner-insert requests.
- Timeline v1 (`vp/domain/timeline.py`): tracks (video/insert/alt/audio/
  music/sfx/caption/graphics), clips with keyframed transforms, caption
  clips with word timings, transitions, pinned inserts with durable anchors.

## Feature matrix (§5.13) and how each is expressed

| Feature | Edit-plan → timeline | Renderer (FFmpeg) |
|---|---|---|
| Hard cuts | `Transition(kind="cut", duration=0)` | overlay cascade boundary |
| J-cut / L-cut | audio clip placed shifted vs its video clip (J: audio leads; L: audio trails) with `crossfade_in/out_s` | independent audio timeline + `acrossfade`-style overlap via amix |
| Cross-dissolve | overlap pair by `duration` on alternating video tracks + `Transition(kind="cross_dissolve")` | grouped `xfade=transition=fade` chain |
| Dip to colour | as above, kind `dip_to_color` | `xfade=transition=fadeblack` |
| Slide / zoom | kinds `slide` / `zoom` | `xfade=transition=slideleft` / `zoomin` |
| Zoom / jump closer in one shot | `transforms` keyframes on ONE clip (two keys at the same time = hard jump); never the same clip used twice | `perspective` with sub-pixel sampling, up to 1.5x overscan so large footage stays sharp |
| Speed | `speed` on a video clip; a clip a little too short for its place plays down to 0.75x instead of leaving a gap | `setpts` |
| Several clips side by side | `window` (group, index, count) on 2 to 5 clips; the first on V1, the others on W1 to W4 | the renderer owns the layout: side by side in 16:9, stacked in 9:16, the first clip fills the picture until the others slide in; behind them stands a blurred, darker copy of it. The first clip shows its whole picture alone and then the part that suits its window (`window.rect`). A split screen stays only when the most important face and the main thing (`keep`) are surely whole in every window, or the windows show nearly the whole clips; otherwise the clips follow each other full screen at the same moments (`vp/framing.py`) |
| Rotation, opacity curves, freeze frames | schema only | refused with `RenderPlanError`, never skipped |
| Pan-and-zoom on stills | two `transforms` on a `StillClip`: closer, along it, back, along it the other way, in turn | one even movement of 6 to 7 percent of the picture a second, 18 to 30 percent in all (less in a shot under 2 s), never past the edge; `vp/framing.py` turns it to the person or main thing |
| PiP / full-frame cutaway | pinned insert `treatment.placement` | V2 overlays above V1 by cascade order |
| Blur-fill (aspect mismatch) | `treatment.fit="blur_fill"` / `CropFit` | `gblur` background + centred foreground |
| Karaoke captions | `CaptionClip(words=…)` from narration timings | libass `\k` tags, explicit `fontsdir`, RTL via HarfBuzz/FriBidi |
| Music ducking + fades | `AudioClip(duck_under_speech, fades)` | `sidechaincompress` keyed by the levelled voice (about 12 dB under speech, back in pauses), `afade`, `amix`, `loudnorm` |
| Colour look | `ColorMetadata.look` (style profile) | normalization chain (M3+ LUT hook) |
| Colours of the file | none | `FILM_COLOURS`: every film and every part of a long film is converted to bt709 and marked so |
| Derived 9:16 | separate timeline version (own crops/layout) | same renderer, vertical preset (540×960) |
| Text on screen: openings, number, list, chapter | `GraphicsClip(spec=GraphicSpec(...))` | drawn by Chrome or Edge as a transparent film, laid over the video |
| Captions `box_word`, `pop_word`, `calm_plate` | `CaptionClip(animation=...)` | same way; `word_highlight` stays with libass |
| Graphics with a ready picture | `GraphicsClip(artifact=...)` | refused with `RenderPlanError`, never skipped |

## People stay in the picture, and no text covers a face

`vp/framing.py` looks at the finished edit once more, in 16:9 and again in 9:16. It is free:
a small face model (`config/models/`) runs on this computer.

- **Upright picture:** each wide clip shows the part with the important people
  (`crop_fit.rect`), not always the middle. If captions would lie on a face, the picture is up
  to 1.25x closer, which lifts the face. A clip without a face shows the middle as before.
- **Hands and the thing in use:** a stock clip can carry `keep`, the left and right edge of what
  must stay whole, as shares of the picture (of its middle 16:9 part when it is wider). The
  picture check says it; the compiler hands it on in `visual_intent`. The upright picture then
  shows all of it. If it is too wide for the phone, that part stands over the full width on a
  blurred ground (`BAND`). When every sure face lies outside `keep`, it is not believed.
- **Text on screen:** the first good place without a face, for the whole time the text is
  seen, smaller if needed (`GraphicSpec.place`, `size`). In an upright film the picture makes
  room if it must: it stands lower and smaller on its blurred ground, the text above the faces.
  With no such place the text is left out; the timeline's `notes` and a warning in the log say which one.
- **The card behind a text** is light on a dark picture and dark on a light one
  (`GraphicSpec.tone`). The brightness just around its place decides, at its worst spots, so it
  also holds on a picture that is half dark and half light. Both cards have a thin ring and a
  shadow in the opposite tone.
- **Jump closer:** goes to the people instead of the middle.
- Without the finder (package or model missing or broken) the video is still made as before, and
  the edit check shows a warning, `people_in_view`. The same check says how many clips had no face.

`vp/media/people.py` can be used by any part: `check_ready()`, `faces_in(picture)` and
`faces_shown(media, start_s, length_s)`. It says where a face may be, never who it is. `Face.maybe`
marks the unsure ones, and no face found is no proof that nobody is there. Licences:
`config/models/ASSETS.md`.

## Films with many clips are made in parts

One FFmpeg keeps every clip of its graph open. 41 stock clips at once took over 5 GB of
memory, and the time grows much faster than the number of clips. So a film with more than
`MOST_CLIPS_AT_ONCE` clips is drawn in parts of about `CLIPS_PER_PART` (`vp/media/renderer.py`)
and joined without a second encoding. Good to know:

- A part ends only at a clean cut, never inside a client's clip, a fade or a window group.
  A film whose clips all fade into each other can therefore not be divided.
- Every part works on the clock of the whole film. The sound is made in one go.
- `tests/test_long_films_are_made_in_parts.py` compares every picture with a film made in
  one go. Run it after each change to the graph; the technical check does not see a clip
  that is one picture early.

## Golden edit

`tests/test_golden_edit.py::golden_timeline` is the documented golden edit:
6 visual clips over 10 s including a cross-dissolve pair (0.5 s overlap on
V1/V3), a dip-to-colour pair, a slide, a full-frame owner photo insert
(blur-fill + pan/zoom), a pip owner clip, two audio clips demonstrating
J/L-style offsets with a crossfade, a ducked music bed, and English + Urdu
karaoke captions. It must render in both 16:9 (960×540 proxy / 1920×1080
master) and the derived 9:16 version; Urdu must be verifiable in final
pixels (font: `config/fonts/NotoNastaliqUrdu-VF.ttf`, OFL).

## Free pace and recipes (`vp/recipes.py`)

For videos cut from planned beats the planner chooses length and treatment per
shot, inside the style's shortest and longest shot. The opening is quick, a
picture starts with its own sentence, cuts sit on words or pauses, and quick and
calm stretches follow each other. A shot is `full`, `jump_closer` (one clip that
steps closer on a word) or part of `windows_2` to `windows_5`. The choice comes
from the narration itself: the same input always gives the same edit. The style
limits the jump with `pacing.punch_in_max_zoom`; below 1.2 there is none.

A split screen the director asked for may last up to one and a half times the longest shot
(`WINDOWS_LAST`), because the picture changes when the others join. The edit check counts the
time before and after that moment one by one; its limit for each is the style's longest shot.
A first clip too short for its split screen is shown alone, and the others follow it.
A wished split screen that is lost counts as much as two pictures away from their words
(`_LOST_WISH`), so it does not lose by a hair. When two wished ones leave fewer than nine in ten
pictures on their own words, the director tries each alone.

A picture belongs to its sentence. Every second it is shown away from that sentence costs
in the search, more than an uneven length or a slow opening. Among plans that pass the
finished-file check, the one with the most pictures on their own words wins; pace and a
quick opening come after that. Only when no such plan changes its pace enough do later
rounds make it cheaper to move a picture away.

Two pictures beside a soft fade last at most 7.5 s together, because such a fade is easily
missed. Where their own words last longer and many pictures would otherwise leave their
sentences, the new section begins with a plain cut instead. A plan without this limit
counts only when no other plan passes.

Nothing fades beside the speaking person: a change to or from the person is always a cut, in
every style, so no other picture lies over the face.

In the first 15 s the planner prefers plans in which no picture stands still for more
than about 3.5 s, longer in a style with long shots. The first three pictures get the
fewest words, so this needs no extra clips. It is a preference, not a check: a picture
near its sentence and an opening without unrest count too, and a director who asks for
a calm shot gets one.

The planner also gets the changes of the client's last three approved videos and
cuts differently, also when the text is the same. The finished file is compared
with the same videos: what was approved after the timeline was built does not count.

## The AI director (`vp/director.py`)

A profile switches it on with `model: script` at `edit_planning`; it then uses the
provider and the model of the script. One AI call chooses pace and treatment for every sentence, and lists of names to show while they
are spoken. For each phrase it is told what can happen there (`possible_treatments`): no jump in
a style that has none, no windows in the opening, beside a fade or where time and pictures do not
allow them. When the planner gets `keep` (scene id to edges), windows are offered only where the
main things fit them. Where three windows have no room, two are shown. It only picks from the menu:

- Words on screen must be spoken there, word for word. A quote is refused when its
  sentence holds a denial, a doubt, a source or a limit that the quote leaves out.
  Numbers and statements wait for the fact check to mark every sentence.
- The plan is measured with the rhythm check before anything is rendered. If its pace
  does not pass, all pace wishes are dropped.
- An unusable answer is asked for once more. After that, or when a call fails or
  nobody knows whether it was paid, today's automatic edit is used, and `direction`
  in the plan says why. A spending limit stops the run.

## Music (`vp/adapters/builtins/music_library.py`), not switched on yet

The adapter `music_library` takes a track from the folder in `VP_MUSIC_DIR`. Its
`tracks.json` names title, author, licence, source, SHA-256 and moods of every track.
Only public domain (CC0) is accepted, and only the exact file whose licence was
checked. A track is repeated with soft joins or cut to the length of the video, brought
to one loudness and faded out; the mix lowers it under the voice. Nothing is
downloaded by the program. A profile switches it on: `music: {adapter: music_library}`,
and `music` leaves `not_used`. The mood follows the script style: news is `serious`,
explainer `calm`, marketing `upbeat`, everything else `neutral`.

## Rhythm of the finished file (`vp/media/rhythm.py`, revision `rhythm-v2`)

The technical check measures what the viewer sees change in the rendered file.
Text that comes or goes is not a new picture: a change that stays in one part, as large as
a caption or a text box, does not count, unless the edit has a new picture or window at that moment.
This replaced the fixed "wide, medium, close" order (owner, 27 Dec 2026).

| Check | Passes when |
|---|---|
| `opening_change` | the picture changes within 3.5 s |
| `longest_unchanged` | nothing stays unchanged longer than 8 s |
| `pace_changes` | the slowest three shots last at least 1.75 times the quickest three (from 9 shots) |
| `unlike_recent_videos` | fewer than 80% of the changes in the first 20 s match an earlier video; compared with the client's last three approved videos |

All four December 2026 videos fail the first and third check.

The edit check also measures `pictures_with_their_words`, from the finished edit and not
from the plan: how much of the time each picture is shown during its own sentence. Below
75 % the owner gets a warning at the second approval, below 50 % the edit stops. The
numbers are `OWN_WORDS_WANTED` and `OWN_WORDS_LEAST` in `vp/recipes.py`.

The planner measures its own plan in the same way and stops there below 50 %. That is before the
lips of a speaking person are bought; voice and pictures are kept for `vp resume`.

When a cut is too even for `pace_changes`, the planner aims for it: it makes the slowest three
shots slower and the quickest three quicker, at the lowest price that is enough (`_leans`), so
the change happens inside the sentences where possible. A wish of the AI director for pace or
treatment is left out when the pictures stay clearly better with their words without it; the
note in the plan says so. A film that the edit check has stopped keeps its paid voice and
pictures: `vp resume` plans the edit again after the repair
(`tests/test_a_stopped_film_goes_on.py`). Only the short model calls that belong to the edit are
made again, and with a presenter in a wide film the person's seconds, when the new edit moves them.

The planner takes its limits from this check and aims a little inside them, so a
picture is never planned longer than 7.5 s, whatever the style says. A style must
leave room for a changing pace: `min_shot_s` at most 2.8 and `max_shot_s` at least
2.1 times as long. Any other style is refused when it is loaded, before anything is
paid. `tests/test_every_style_passes_its_own_check.py` plans narrations of 30 to
180 s in every shipped style.

## Text on screen (`vp/media/graphics.py`)

- **Openings:** `hook_pop`, `hook_slam`, `hook_band`, `hook_rise`. **Others:**
  `number` (counts to the figure as written), `list` (2 to 4 items), `chapter`.
- A scene asks for text with `graphics: [{"template": ..., "text": ..., "at_s": ...,
  "hold_s": ...}]`. The words come from the script; the editor adds none.
- Limits per text: 6 words in English, 5 in Urdu; two lines in 16:9, three in
  9:16. Longer text, or two texts at once, stops for human review.
- Urdu is always animated as whole words, because its letters join.
- The placement follows the shape of the video, so 16:9 and 9:16 use the same clip.
- Only bundled fonts, and the browser gets no network. Without Chrome or Edge the
  render stops with a clear message (`VP_BROWSER` can name another browser).

## Rules

- A video with a lip-synced presenter runs at 25 pictures per second, whatever the
  target says, so each presenter picture is shown exactly once. All other videos,
  and the offline template presenter, keep the target's rate.
- The film ends 0.7 s after the last sound of the voice, not on the last word. The
  renderer fills the sound for that moment. A film never passes the longest length of
  its format because of it, and one with a presenter made before the edit has no pause.
- The voice is heard to its end. The compiler refuses to work without the length of
  the recording. The technical check always compares sound and picture length, and
  looks up the last half second of the recording in the finished sound, so music
  that plays on cannot hide a voice that stopped (`vp/media/voice_check.py`). At
  most 1 s may follow the voice, unless a client clip with its own sound does.
- Same-track video overlap is invalid; dissolve pairs overlap across
  different tracks and are joined by the renderer into one xfade chain.
- A client clip with a timecode starts at exactly that second. If it does not
  fit before the end of the video, the run stops for human review.
- A client's own clip that fills the picture may be any length (owner, 28 Dec 2026).
  Its seconds are left out of the rhythm check, as if they were cut from the film;
  the picture before it and after it is judged as strictly as ever. A small window
  beside our picture counts as before. The planner knows the clips and cuts around
  them; planner, compiler and check share `vp/client_clips.py`. When client clips
  fill more than half of the video, approval 2 shows a note. Known limit: some of our
  own pictures stay unseen under a long clip (3 to 4 of 15 under 20 s), because their
  number is fixed before the cut. That costs nothing with free stock footage; it
  matters once made pictures or a presenter are paid for there.
- A client's clip always lies above our own footage, also when our next cut starts
  under it.
- A client clip without an end time plays 3 s, or to its own end if that comes first.
  Its length and sound are read from the file; a file that cannot be read stops the run.
- In a tall video with a lip-synced person who fills the picture, captions with the
  position `center` move down to about three quarters of the height, for the whole
  video. The drawn looks are always there. In a split picture the middle stays.
- `captions.style` chooses the caption look. `box_word`, `pop_word` and `calm_plate` are
  drawn by the browser; `word_highlight` is burned in by FFmpeg. Size and place of the
  drawn looks belong to the look, not to the style. The news styles use `pop_word` in both
  shapes: white letters, a thin dark line, no box, and the spoken word in soft yellow
  (chosen by the owner on 31 Dec 2026).
- `box_word` and `pop_word` have a firm dark line around every letter, so they can be read
  on a white picture too. `calm_plate` has its dark plate.
- Before footage and voice are paid, the pipeline refuses a saved job whose style can
  never pass the rhythm check. A voice that comes back without a length stops the run.
- Words without a length (a voice service sometimes returns these) get a short
  place of their own in captions and subtitles; other word times never change.
- Pinned inserts are never dropped, moved or covered; review edits that
  would touch them are refused (HTTP 409).
- Every human edit or OTIO import creates a NEW immutable timeline version
  with `parent_version` set; downstream render/QC runs are invalidated.
