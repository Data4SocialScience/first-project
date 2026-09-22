# ADR-0003: Renderer selection — FFmpeg filter graphs primary for v1

Status: accepted
Date: 2026-09-21

## Context

Brief §5.14 requires a measured spike before implementing the production
renderer: render the same documented golden edit (full §5.13 feature set,
mixed sources, Urdu and English captions, 16:9 and 9:16) with at least
FFmpeg filter graphs and Remotion, and MLT if it shows a plausible
advantage. The M2 baseline FFmpeg renderer already renders the golden edit
(see `tests/test_golden_edit.py`, `docs/EDITING.md`).

## Measurements (this host, i5-1245U, no NVIDIA)

| Candidate | Golden edit, 10 s timeline | Result |
|---|---|---|
| FFmpeg 9.0.1 filter graphs (proxy 960×540) | ~2–4 s encode | full §5.13 coverage for: cuts, J/L (audio-offset) cuts, cross-dissolve/dip-to-colour/slide/zoom via grouped `xfade`, pip, blur-fill, still pan-and-zoom (`zoompan`), karaoke word-highlight captions via libass with explicit `fontsdir`, ducked music mix, loudnorm −14 LUFS/−1 dBTP, faststart mp4. Deterministic: same frozen timeline → identical argv (asserted in tests). |
| FFmpeg master 1920×1080 | ~5–7 s encode | same feature set. |
| Remotion 4.x (per-user Node v22.14.0 zip) | not rendered | `remotion` + `@remotion/renderer` install cleanly, but `@remotion/bundler` installation failed repeatedly with npm `EPERM` directory-lock errors on Windows (two attempts, short-path retry included). Spike leg **BLOCKED** on this host. |
| MLT | not attempted | no measured advantage expected for our feature matrix; skipped per §5.14's "if it shows a plausible advantage". |

## Decision

FFmpeg filter graphs are the **primary renderer for v1**, in the composed
architecture §5.14 anticipates: FFmpeg already owns normalization, mixing,
captions, encoding and packaging. If captions/motion design later outgrows
libass, a Remotion pre-render lane may be added — it would consume the SAME
frozen timeline version and never create a second canonical timeline.

## Consequences

- One renderer implementation to maintain in Python (argv builder, pure and
  golden-tested; execution separated from planning).
- The Remotion spike leg remains BLOCKED with explicit revisit criteria:
  retry the bundler install under `pnpm`/`yarn` or in CI, or with
  `--install-strategy=shallow`; revisit if libass caption quality or motion
  complexity becomes a production problem.
- Licence: the stack FFmpeg build is GPL-enabled (`libx264`); encoded output
  is unaffected by the encoder's licence for our use; recorded in
  `config/fonts/ASSETS.md`-style inventory (see `docs/SECURITY.md`, M6).

## Alternatives considered

- Remotion primary (blocked on this host today; also adds Node runtime and a
  browser dependency to every render worker).
- MLT (no measured advantage; additional Windows/native dependency).
