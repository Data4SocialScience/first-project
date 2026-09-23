# Adapter: example_llm_research

The `example_llm_research` adapter connects to OpenAI-compatible chat completion APIs to conduct web-grounded research, extract factual claims, and compile structured evidence dossiers from topic briefs. Use this external adapter for live, automated research phases when external network access is permitted.


- **Capability**: research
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
- **Required Secrets**: ['VP_SECRET_EXAMPLE_LLM_RESEARCH']

## Provider Identity & Cost
- **Provider**: example_llm_research
- **Model Revision**: None
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {'http_5xx': 'RETRYABLE', 'http_4xx': 'FATAL', 'timeout': 'UNKNOWN_OUTCOME'}
- **Known Limitations**: remote provider; request ids recorded, never assumed reproducible
