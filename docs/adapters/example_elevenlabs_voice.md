# Adapter: example_elevenlabs_voice

The `example_elevenlabs_voice` adapter connects to ElevenLabs-compatible speech synthesis HTTP endpoints, generating voiceover audio while capturing character-level timing metadata for subtitle synchronization and lip-sync alignment. Use this external adapter when live AI narration is explicitly enabled by network policy and approved budget.


- **Capability**: voice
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
- **Required Secrets**: ['VP_SECRET_EXAMPLE_ELEVENLABS_VOICE']

## Provider Identity & Cost
- **Provider**: elevenlabs_compatible
- **Model Revision**: eleven_v3 (pinned)
- **Billing**: Free / local execution for offline fixtures; remote calls rate-carded at $0.30 per 1,000 characters ($5.00/month Starter tier covers 30,000 characters). Full Urdu language support confirmed.

## Failure Mapping & Limitations
- **Failure Types**: {'http_5xx': 'RETRYABLE', 'http_4xx': 'FATAL', 'timeout': 'UNKNOWN_OUTCOME'}
- **Known Limitations**: remote provider; request ids recorded, never assumed reproducible
