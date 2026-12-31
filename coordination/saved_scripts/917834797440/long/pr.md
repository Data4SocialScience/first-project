A 20-minute film did not hold in main. A free test film (286 real stock clips, 20 minutes of real Urdu voice, drawn captions, 24 texts) showed four faults:

| Found | Now |
|---|---|
| One FFmpeg opened all clips at once: over 6 GB for the small preview, still rising when I stopped it. 41 clips already took over 5 GB. | Films with more than 20 clips are made in parts of about 6, two at a time, and joined without a second encoding. |
| Planning the cuts took 316 s | 10 s, with the same cuts in 124 compared searches |
| Windows went to standby during the render; FFmpeg nearly stood still while its time limit ran | Every FFmpeg run asks Windows to stay awake. No setting is changed; on battery Windows grants it only for minutes. |
| The finished-file check can miss a soft fade between two alike pictures, and the film then fails at the very end ("8.13 s without a change") | The planner keeps the two shots beside a soft fade under the limit together. No limit was changed. |

**Checked**
- A film in parts against the same film in one go: every picture compared (3,000 of a real film, 621 in the new test with a client's clip, a fade, captions and text). Only encoder noise differs.
- The 20-minute preview was made with at most 1.5 GB (parts of 12, one at a time) in 20 minutes on the busy PC; all checks passed except two. "Longest unchanged" is repaired by the planner change above. "Frozen" came from one of my old test clips, which the real clip search refuses at download. The preview has not been made again since.
- Tests of the changed files: all pass.

**Not proven yet**
- The full-size 20-minute film has not finished. My attempt ran into the 90-minute limit because the PC was in standby for most of it. Measured on short pieces, it should take about 40 minutes plus the text. It runs when the PC is free after the owner's test video.
- The 20-minute vertical version has not been rendered.
- Full test suite not run by me.

A film in which every clip fades into the next cannot be divided and is still made in one go. No paid call, $0 spent.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
