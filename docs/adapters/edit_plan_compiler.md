# Adapter: edit_plan_compiler

The `edit_plan_compiler` adapter deterministically translates high-level editorial plans into concrete, validated timeline v1 data structures. It resolves transition overlaps across alternating video tracks, positions audio crossfades for J/L cuts, and guarantees that pinned owner inserts are never dropped, moved, or occluded. Use this adapter in all pipeline workflows following edit planning.


- **Capability**: timeline_building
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
