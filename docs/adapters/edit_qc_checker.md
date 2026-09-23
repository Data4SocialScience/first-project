# Adapter: edit_qc_checker

The `edit_qc_checker` adapter inspects compiled timelines against strict editorial quality rules, detecting unwanted black gaps across base and transition tracks, excessive B-roll reuse, pacing irregularities, and anchor insert coverage violations. Use this adapter to validate timeline assembly prior to media rendering.


- **Capability**: edit_qc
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
