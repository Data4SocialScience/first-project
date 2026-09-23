# Adapter: fake_owner_media_analysis

The `fake_owner_media_analysis` adapter inspects imported owner photos and video clips to extract dimensions, aspect ratios, and facial anchor coordinates without sending data to external APIs. Use this adapter to catalog owner media during asset ingestion.


- **Capability**: owner_media_analysis
- **Version**: 1.0.0
- **Deterministic**: True
- **Bench Only**: False

## Licences & Legal Attribution
- **Code Licence**: MIT
- **Model Weight Licence**: None
- **Commercial-Use Status**: cleared

## Network & Data Handling
- **Allowed Hosts**: []
- **Redirect Policy**: deny
- **Data Retention**: local-only
- **Owner Media Leaves Machine**: False
- **Required Secrets**: []

## Provider Identity & Cost
- **Provider**: builtin_offline
- **Model Revision**: none
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {}
- **Known Limitations**: Offline deterministic fixture; suitable for local testing and CI.
