# Adapter: dry_run_publisher

The `dry_run_publisher` adapter simulates platform delivery (such as YouTube uploads) by generating auditable publish intent records without making live network connections. Use this adapter during offline execution, continuous integration, and test workflows where external publishing must be structurally prevented.


- **Capability**: publishing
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
- **Data Retention**: intent-records-only
- **Owner Media Leaves Machine**: False
- **Required Secrets**: []

## Provider Identity & Cost
- **Provider**: builtin_offline
- **Model Revision**: none
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {}
- **Known Limitations**: Offline deterministic fixture; suitable for local testing and CI.
