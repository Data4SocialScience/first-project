# Adapter: example_stock_provider

The `example_stock_provider` adapter interfaces with remote commercial stock video libraries to search, preview, and download licensed B-roll footage with verifiable provenance and license attribution. Use this external adapter when populating visual scenes with live stock assets under an active network policy.


- **Capability**: stock_broll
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
- **Required Secrets**: ['VP_SECRET_EXAMPLE_STOCK_PROVIDER']

## Provider Identity & Cost
- **Provider**: example_stock_provider
- **Model Revision**: None
- **Billing**: Free / local execution for offline fixtures; remote providers bill per provider rates when enabled.

## Failure Mapping & Limitations
- **Failure Types**: {'http_5xx': 'RETRYABLE', 'http_4xx': 'FATAL', 'timeout': 'UNKNOWN_OUTCOME'}
- **Known Limitations**: remote provider; request ids recorded, never assumed reproducible
