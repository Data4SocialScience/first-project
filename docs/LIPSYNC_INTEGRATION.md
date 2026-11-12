# Supplied-media lip-sync adapter

The `lipsync_avatar` adapter connects this pipeline to the separate avatar
repository through its `lipsync.pipeline_bridge` command. The pipeline owns the
`AvatarRequest`/`AvatarResult` contract, stage run, ledger reservation and final
artifact lineage. The avatar repository owns its model setup, inference,
provider job recovery and output validation. The two repositories remain
independently installable.

The `vp avatar-scene` command runs a single supplied 16:9 scene. It imports the
source video and narration into the pipeline artifact store, checks their hashes,
then dispatches the avatar stage. It does not generate a script or narration,
run the full editorial pipeline, or publish a video. Multi-scene batching and
photo animation are outside this adapter's scope.

## Safety and result semantics

- The default backend is offline. A paid Hugging Face run requires explicit
  run approval, the allow-listed network policy, owner-media egress permission,
  and a pipeline ledger reservation.
- Interrupted or ambiguous provider operations retain an unknown outcome and
  must be recovered against the same recorded identity and attempt. They must
  not silently submit a replacement job.
- The adapter imports output bytes only after checking the bridge identity and
  output hash. The video artifact retains source, narration and timing inputs as
  parents; the bridge record is retained as evidence.
- Before importing a successful result, it also requires the package's full
  decode/audio validation and verifies one 1920×1080 H.264/yuv420p video stream
  on the exact 25 fps timestamp grid, plus one audio stream.
- `audio_alignment_offset_s` is `null` when mouth-to-speech alignment was not
  measured. Container stream start offset is reported separately and must not be
  presented as lip-sync quality.
- The manifest marks owner-media egress and licensing limitations. A successful
  adapter call does not establish commercial clearance or visual quality.

## External dependency

The avatar repository and its Python environment must be available on the host.
The scene specification points to that repository, its interpreter, a prepared
request, backend configuration, durable store and bridge record. Those paths
and provider settings are machine-specific configuration; they are not vendored
or inferred by this repository. The offline integration test mocks the bridge
process and does not make provider calls.
