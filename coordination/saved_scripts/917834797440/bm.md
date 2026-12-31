Today's real videos have no music. This adapter takes a track from a local folder. **Not switched on:** no profile names it, and no track is included.

- `tracks.json` in `VP_MUSIC_DIR` lists title, author, licence, source, SHA-256 and moods. Only CC0 is accepted, and only the exact file whose licence was checked. Anything unclear stops the run; no test tone slips in.
- The same job always gets the same track. A track is repeated with soft joins or cut to exactly the length of the video, brought to one loudness and faded out. The existing mix lowers it under the voice.

**Source I propose:** the FreePD collection, CC0. The site closed in 2025; the Internet Archive keeps a copy (`archive.org/details/freepd`). A mirror of the original page answers "Can I include this music in an app that generates movies for users?" with yes.

**Needed to switch it on:** the owner's OK for the download, one line in the profile, and one line in `pipeline.py` that passes the mood (without it every video gets a `neutral` track).

**Seen, not changed:** the policy check takes its music clearance from the test fixture's rights record (`music:background_music`), not from the track. The licence is checked here and saved with the artifact.

**Checked:** 21 related tests with generated tones. **Not checked:** real tracks; nobody has listened yet.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
