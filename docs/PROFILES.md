# Stack Profiles

Stack profiles choose capability adapter bindings, fallback chains, and secret references (brief §5.5). A stack profile is defined in YAML, validated against the adapter registry, and frozen as a SHA-256 digest at job creation.

---

## 1. Resolution Hierarchy & Freezing

Configuration resolves through a strict four-level hierarchy:
1. **Built-in Defaults**: Base configuration packaged with the codebase.
2. **Tenant Configuration**: Tenant-level defaults and policies.
3. **Format Profile**: Preset constraints for `long_form` (16:9) or `shorts` (9:16).
4. **Job Overrides**: Explicit overrides provided in the intake request.

At job start, the resolved stack profile is serialized into canonical JSON and hashed:
- The hash is stored with the job and stamped on every produced artifact (`profile_hashes`).
- Secret references (`VP_SECRET_*`) are preserved as variable names, never values.
- Unknown or mutable provider defaults are treated as unverified.

---

## 2. Shipped Stack Profiles

### 2.1 `offline_fake` (`config/profiles/offline_fake.yaml`)
- **Status**: `REAL` / Runnable.
- **Network**: Zero outbound network (`deny` policy).
- **Cost**: $0.00 (all offline deterministic fixtures).
- **Bindings**: All 29 offline builtin adapters (`fake_research`, `fake_voice`, `placeholder_avatar`, `fake_stock`, `ffmpeg_renderer`, etc.).
- **Purpose**: Fast, fully local end-to-end production testing, CI, and verification without third-party dependencies.

### 2.2 `baseline_external_disabled` (`config/profiles/baseline_external_disabled.yaml`)
- **Status**: Non-runnable by policy (`runnable: false`).
- **Network**: Bound to `example.api.local` external adapters (`example_llm_research`, `example_elevenlabs_voice`, `example_stock_provider`, `example_video_gen`).
- **Gating**: Live calls remain disabled until explicit owner run approval and budget are granted.
- **Fallbacks**: Configured with fallback chains pointing to `offline_fake` adapters if live calls fail or are blocked.

### 2.3 `self_hosted_gpu_template` (`config/profiles/self_hosted_gpu_template.yaml`)
- **Status**: `TEMPLATE` / Non-runnable.
- **Purpose**: Documented template for connecting to a remote self-hosted GPU inference pod via outbound HTTPS protocol (brief §5.3).
