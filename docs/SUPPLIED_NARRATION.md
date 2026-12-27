# Use an existing narration recording

A brief can now include `supplied_narration`. The pipeline copies a PCM16 WAV, its transcript and word timings into its artifact store before research. It uses the transcript as the script and imports the audio at the voice stage. Script writing and TTS providers are skipped for this path. Research, evidence review, script review, shot planning, quality checks and both human approval gates still run under the selected profile.

Required brief field:

```yaml
supplied_narration:
  audio_path: /absolute/path/narration.wav
  audio_sha256: REPLACE_WITH_SHA256
  transcript_path: /absolute/path/transcript.txt
  transcript_sha256: REPLACE_WITH_SHA256
  timings_path: /absolute/path/word-timings.json
  timings_sha256: REPLACE_WITH_SHA256
  synthetic: true
```

Declare `synthetic: false` for a human recording. This declaration records origin; it does not establish media rights. Existing rights, disclosure and publishing gates still apply. Paths are resolved from the command's working directory; absolute paths are recommended.

The timing file contains:

```json
{"word_timings": [{"word": "انصاف", "start_s": 0.5, "end_s": 1.0}]}
```

Timings must be finite, nonempty, ordered, non-overlapping and inside the WAV duration. Their words must match the transcript after ignoring whitespace and punctuation. These structural checks do not establish acoustic alignment; review the rendered captions by listening. Use the audio's measured duration as the target, rounded to whole seconds if required by the brief.

Hashes bind each local input. Input errors stop the run instead of falling back to generated speech. Reviewed script changes are rejected if they no longer match the recording. Snapshotted artifacts, rather than mutable source files, are used after Approval 1. Their references are included in that approval bundle. Supplied-script and supplied-voice operations use normal stage records and cache keys.

For a production profile, use `vp run brief.yaml` with the existing credentials and approval setup. Other stages can still make provider calls. Supplying audio does not make an external profile offline.

For a no-charge integration test, place only the `supplied_narration` mapping's contents in a JSON file and run:

```bash
uv run vp demo offline-e2e \
  --topic 'عدل و انصاف روزمرہ زندگی میں' --language ur --duration 49 \
  --supplied-narration /absolute/path/supplied.json \
  --work-dir artifacts/supplied-demo --no-shorts
```

The demo uses your real audio/transcript with fixture research and visuals. Default fixture photo/clip inserts are omitted because their hardcoded script anchors do not exist in supplied text. It retains the human approval pauses. Pass the same work directory and database to approval/resume commands. `--auto-approve` is available for isolated offline validation only; it is not a real production acceptance record.

This feature does not yet reproduce a curated stock selection or the standalone preview's exact layout. It does not implement the avatar-engine integration.

## Your own address and phone number

The text is checked like any other script. A web address or phone number in it passes only when the brief's `cta`
names the same one, for example `cta: "Order at example.com/noor or call 0300 1234567"`. Any other address or number
that is not in the saved sources stops the job, because the recording cannot be changed automatically.
