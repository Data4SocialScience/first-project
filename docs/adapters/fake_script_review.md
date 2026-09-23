# Adapter: fake_script_review

The `fake_script_review` adapter evaluates draft scripts against readability, pacing, and tone metrics, outputting suggested refinements. Use this adapter to simulate editorial script polishing in offline runs.


- **Capability**: script_review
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
