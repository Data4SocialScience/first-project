# Bundled font assets — licence inventory

| File | Family | Version source | Licence | Licence evidence | Retrieved | SHA-256 |
|---|---|---|---|---|---|---|
| `NotoNastaliqUrdu-VF.ttf` | Noto Nastaliq Urdu (variable, wght axis) | google/fonts `ofl/notonastaliqurdu` @ main (2026-09-21) | SIL Open Font License 1.1 | `OFL.txt` (bundled alongside, verbatim) | 2026-09-21 | `98A4787F34EB6FDE57FB9A1121A8F216301196AB0DA98EA110CAD581BE8ABBCD` |
| `Gulzar-Regular.ttf` | Gulzar | googlefonts/Gulzar `fonts/ttf` @ main | SIL Open Font License 1.1 | `OFL-Gulzar.txt` | 2026-10-25 | `449A69DA44F3249E94A0ED3DC4C458E78762273AC81A451FD135A4EF8490CDEA` |
| `NotoNaskhArabic-VF.ttf` | Noto Naskh Arabic (variable, wght axis) | google/fonts `ofl/notonaskharabic` @ main | SIL Open Font License 1.1 | `OFL-NotoNaskhArabic.txt` | 2026-10-25 | `67B5A525A661B607971FBD3F96A81B89D3A768E74534FCA84F18AC97E6FAB72F` |
| `NotoSans-Regular.ttf` | Noto Sans | notofonts/latin-greek-cyrillic, system package file | SIL Open Font License 1.1 | `OFL-NotoSans.txt` | 2026-12-11 | `478C558EA716033CD60C03438F628DFA75694DCF6B5F6D505A2F05FD2B4F3823` |

Notes:
- OFL 1.1 permits redistribution and commercial use (with licence text
  preserved); embedding in rendered video frames is permitted use.
- This is the variable-font build; libass/FreeType renders the default
  instance. If a static weight is later preferred, re-record a new row here
  with its own hash — never overwrite a row's evidence.
- Captions must always load fonts from this directory (explicit `fontsdir`);
  system font lookup is forbidden (brief §3).
