# Style Profiles

Style profiles control editing decisions, shot durations, visual pacing, transitions, music ducking, and caption styling (brief §5.13). They are swappable through configuration without altering timeline compilation logic.

---

## 1. Editorial Parameters

A style profile YAML document defines:
- **Pacing**: `max_shot_length_s`, `target_broll_frequency_s`, `min_clip_duration_s`.
- **Transitions**: Allowed transition set (`cut`, `cross_dissolve`, `dip_to_color`, `slide`, `zoom`) and default duration (`transition_duration_s`).
- **Motion & Zooms**: Emphasis punch-in scale (`punch_in_scale`, e.g. 1.15), pan-and-zoom speed for still images.
- **Audio Mixing**: Music volume, speech ducking attenuation (`ducking_db`, e.g. -14 dB), crossfade durations.
- **Captions**: Position, font family, font size, word highlight color, and animation mode.

---

## 2. Shipped Style Profiles

The repository ships two style profiles that produce visibly and measurably different edits from the identical brief:

### 2.1 `fast_explainer` (`config/style_profiles/fast_explainer.yaml`)
- **Pacing**: High tempo, max shot length 3.5s, rapid B-roll cadence (insert every 2.5–4s).
- **Transitions**: Hard cuts interspersed with dynamic slides and punch-in zooms.
- **Captions**: Large, bold, centered karaoke highlights for high-retention social and explainer formats.
- **Audio**: Prominent, rhythmic music bed ducked tightly under voice cuts.

### 2.2 `calm_documentary` (`config/style_profiles/calm_documentary.yaml`)
- **Pacing**: Deliberate, relaxed tempo; shots of 2.5 to 7.5s. Nothing stays unchanged longer than the 8s the finished-file check allows.
- **Transitions**: Soft cross-dissolves and gentle dips to black/color.
- **Captions**: Lower-third placement with subtle color highlighting.
- **Audio**: Ambient soundscapes and acoustic music beds with gentle fade envelopes.

---

## 3. Proof of Measurable Variance

In `tests/test_golden_edit.py::test_style_profiles_produce_different_edits`, the edit planner is run against the same source brief under both profiles:
- `fast_explainer` produces more video clips with shorter durations (`max(calm_durs) > max(fast_durs)`).
- The transition graphs and shot cadence differ measurably, confirming that style profiles directly drive editorial structure.
