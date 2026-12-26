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
| Speed | `speed` on a video clip | `setpts` |
| Rotation, opacity curves, freeze frames | schema only | refused with `RenderPlanError`, never skipped |
| Pan-and-zoom on stills | `StillClip(pan_zoom=True)` | `zoompan` slow push |
| PiP / full-frame cutaway | pinned insert `treatment.placement` | V2 overlays above V1 by cascade order |
| Blur-fill (aspect mismatch) | `treatment.fit="blur_fill"` / `CropFit` | `gblur` background + centred foreground |
| Karaoke captions | `CaptionClip(words=…)` from narration timings | libass `\k` tags, explicit `fontsdir`, RTL via HarfBuzz/FriBidi |
| Music ducking + fades | `AudioClip(duck_under_speech, fades)` | `sidechaincompress` keyed by the levelled voice (about 12 dB under speech, back in pauses), `afade`, `amix`, `loudnorm` |
| Colour look | `ColorMetadata.look` (style profile) | normalization chain (M3+ LUT hook) |
| Derived 9:16 | separate timeline version (own crops/layout) | same renderer, vertical preset (540×960) |
| Chapter cards / end screen | `GraphicsClip` | overlay (asset PNG; animated variants M3+) |

## Golden edit

`tests/test_golden_edit.py::golden_timeline` is the documented golden edit:
6 visual clips over 10 s including a cross-dissolve pair (0.5 s overlap on
V1/V3), a dip-to-colour pair, a slide, a full-frame owner photo insert
(blur-fill + pan/zoom), a pip owner clip, two audio clips demonstrating
J/L-style offsets with a crossfade, a ducked music bed, and English + Urdu
karaoke captions. It must render in both 16:9 (960×540 proxy / 1920×1080
master) and the derived 9:16 version; Urdu must be verifiable in final
pixels (font: `config/fonts/NotoNastaliqUrdu-VF.ttf`, OFL).

## Rules

- Same-track video overlap is invalid; dissolve pairs overlap across
  different tracks and are joined by the renderer into one xfade chain.
- A client clip with a timecode starts at exactly that second. If it does not
  fit before the end of the video, the run stops for human review.
- Words without a length (a voice service sometimes returns these) get a short
  place of their own in captions and subtitles; other word times never change.
- Pinned inserts are never dropped, moved or covered; review edits that
  would touch them are refused (HTTP 409).
- Every human edit or OTIO import creates a NEW immutable timeline version
  with `parent_version` set; downstream render/QC runs are invalidated.
