# Adapter: fake_evidence_review

The `fake_evidence_review` adapter reviews research claims against verification rules, ensuring that generated narrative points adhere to factual grounding criteria. Use this adapter during content review stages in offline profiles.


- **Capability**: evidence_review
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
