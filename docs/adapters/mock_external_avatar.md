# Adapter: mock_external_avatar

The `mock_external_avatar` adapter is a configuration-pluggable mock implementation of the avatar capability built from `AvatarAdapterTemplate`. It generates synthetic talking-head video streams synchronized with narration audio, preserving continuity group boundaries across multi-scene edits. Use this adapter during M5 contract testing, isolation-mode benchmarking, and to demonstrate that external avatar engines plug into the video pipeline by configuration alone without touching core timeline code.

- **Capability**: avatar
- **Version**: 1.0.0
- **Deterministic**: True
- **Bench Only**: False

## Licences & Legal Attribution
- **Code Licence**: MIT
- **Model Weight Licence**: None
- **Commercial-Use Status**: cleared

## Network & Data Handling
- **Allowed Hosts**: ['mock.avatar.local']
- **Redirect Policy**: same_host
- **Data Retention**: ephemeral; deleted after fetch
- **Owner Media Leaves Machine**: False
- **Required Secrets**: []

## Provider Identity & Cost
- **Provider**: mock_external_avatar
- **Model Revision**: pinned
- **Billing**: Free / local test fixture; simulates remote provider parameters.

## Failure Mapping & Limitations
- **Failure Types**: {}
- **Known Limitations**: mock avatar: renders synthetic talking-head video with continuity metadata
