# Adapter: ffmpeg_renderer

The `ffmpeg_renderer` adapter is the core production rendering engine, constructing and executing comprehensive FFmpeg filtergraphs for multi-track cuts, grouped xfades, picture-in-picture, blur-fill, ASS karaoke captions, and EBU R128 audio normalization. Use this adapter for all final proxy and master video renders.


- **Capability**: rendering
- **Version**: 1.0.0
- **Deterministic**: True
- **Bench Only**: False

## Licences & Legal Attribution
- **Code Licence**: MIT
- **Model Weight Licence**: None
- **Commercial-Use Status**: cleared

## Network & Data Handling
- **Allowed Hosts**: []
- **Redirect Policy**: same_host
- **Data Retention**: unknown
- **Owner Media Leaves Machine**: False
- **Required Secrets**: []

## Provider Identity & Cost
- **Provider**: builtin_offline
- **Model Revision**: none
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {}
- **Known Limitations**: Offline deterministic fixture; suitable for local testing and CI.
