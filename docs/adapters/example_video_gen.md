# Adapter: example_video_gen

The `example_video_gen` adapter manages asynchronous generation of AI video cutaways via remote provider APIs (such as Runway or Luma), handling job submission, status polling, and artifact retrieval. Use this external adapter to produce custom AI-generated b-roll scenes when live generative video is requested.


- **Capability**: video_generation
- **Version**: 0.1.0
- **Deterministic**: False
- **Bench Only**: False

## Licences & Legal Attribution
- **Code Licence**: MIT
- **Model Weight Licence**: None
- **Commercial-Use Status**: cleared

## Network & Data Handling
- **Allowed Hosts**: ['example.api.local']
- **Redirect Policy**: same_host
- **Data Retention**: provider-side; see provider docs
- **Owner Media Leaves Machine**: False
- **Required Secrets**: ['VP_SECRET_EXAMPLE_VIDEO_GEN']

## Provider Identity & Cost
- **Provider**: example_video_gen
- **Model Revision**: None
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {'http_5xx': 'RETRYABLE', 'http_4xx': 'FATAL', 'timeout': 'UNKNOWN_OUTCOME'}
- **Known Limitations**: remote provider; request ids recorded, never assumed reproducible
