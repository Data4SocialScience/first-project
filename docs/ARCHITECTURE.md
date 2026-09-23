# System Architecture

The modular automated video pipeline transforms an approved topic or brief into a verified, publishable YouTube video (in Urdu or English, 16:9 long-form and derived 9:16 Shorts) adhering to contemporary YouTube editing standards.

The internal declarative timeline is always the canonical record; capability adapters, style profiles, and renderers are swappable through versioned configuration without modifying core orchestration code.

```mermaid
graph TD
    subgraph Control Plane
        CLI[Typer CLI / HTTP API] --> Intake[Intake & Job Management]
        Intake --> ProfileResolver[Profile & Style Resolver]
        Intake --> Ledger[Spend & Quota Ledger]
        Intake --> Approvals[Hash-Bound Approvals]
    end

    subgraph Orchestration [Temporal Engine - 1 Top-level Workflow per Job]
        WF[VideoProductionWorkflow]
        WF --> Q_API[Queue: api]
        WF --> Q_CPU[Queue: media_cpu]
        WF --> Q_GPU[Queue: gpu]
        WF --> Q_DEL[Queue: delivery]
    end

    subgraph Capabilities & Adapters
        Q_API --> LLM[Research, Script, Review, Metadata]
        Q_API --> Voice[TTS / Voice Generation]
        Q_API --> Stock[Stock Footage & Image Retrieval]
        Q_CPU --> Planner[Edit Planner & Compiler]
        Q_CPU --> Renderer[FFmpeg Renderer: Proxy & Master]
        Q_CPU --> QC[Technical & Edit QC]
        Q_GPU --> VideoGen[AI Video / Avatar Inference]
        Q_DEL --> Pub[Dry-Run / Resumable Publisher]
    end

    subgraph Storage & Persistence
        DB[(PostgreSQL / SQLite Dual-Backend)]
        ObjStore[(SeaweedFS S3 / Local Filesystem)]
    end

    ControlPlane --> DB
    Capabilities --> ObjStore
    Capabilities --> DB
```

---

## 1. Subsystems and Boundaries

### 1.1 Control Plane
- **Intake & Job State**: Validates briefs, resolves override hierarchies (defaults → tenant → format → job), and freezes profile hashes.
- **Spend Ledger**: Transactional state machine (`ESTIMATED` → `RESERVED` → `SUBMITTED` → `SETTLED` / `RECONCILING` / `RELEASED`). Enforces hard caps per job and per provider/day. Includes an emergency kill switch blocking paid submissions while allowing reconciliation.
- **Approvals Service**: Two hash-bound human gates:
  - **Approval 1**: Freezes script, evidence claim map, narration timing map, and initial animatic.
  - **Approval 2**: Reviews low-resolution proxy, QC reports, and clip-level editorial changes before master render.
- **Review UI**: Local FastAPI application supporting non-destructive timeline nudges (move, trim, swap clips, edit caption text). Creates immutable timeline versions and invalidates downstream stages. Edits attempting to alter pinned owner inserts are rejected with HTTP 409 Conflict.

### 1.2 Orchestration (Temporal)
- Workflows are strictly deterministic: no clock access, random numbers, filesystem operations, or direct network calls.
- One top-level workflow per video with bounded concurrent scene activities.
- Four isolated task queues:
  - `api`: Network-bound provider requests (LLMs, TTS, stock search).
  - `media_cpu`: Local media processing, FFmpeg encoding, audio mixing, caption generation, and QC.
  - `gpu`: Local or remote GPU inference activities.
  - `delivery`: Uploads, publishing dry-runs, and post-publish verification.
- Typed failure classification: `RETRYABLE`, `RATE_LIMITED`, `USER_INPUT`, `POLICY_BLOCKED`, `BUDGET_BLOCKED`, `NOT_SUPPORTED`, `INTEGRITY_FAILED`, `FATAL`, and `UNKNOWN_OUTCOME` (routes to reconciliation).

### 1.3 Declarative Timeline & Renderer
- **Canonical Timeline Schema v1**: Expresses global timebase, frame rate, resolution, tracks (video, overlay, audio, narration, music, sfx, captions), transforms, transitions, and pinned owner inserts.
- **Renderer Selection**: FFmpeg filter graphs serve as the primary renderer (ADR-0003). Remotion spike leg is currently blocked on Windows npm `EPERM`. The architecture remains composed: any future secondary renderer must consume the same frozen timeline version.
- **Multilingual Captions**: Right-to-left shaping and Nastaliq rendering verified in final pixels with bundled `NotoNastaliqUrdu-VF.ttf` font and ASS karaoke formatting.

### 1.4 Network Boundary & Provider Egress
- All external HTTP calls must route through `ProviderHTTPClient`.
- Policy is `deny` by default. Under `allow_listed`, outbound requests are restricted to hosts declared in the adapter's manifest, enforced for HTTPS, redacted of secret headers, and guarded by an owner-written run-approval record.
- **SSRF Defense**: Loopback addresses (`127.0.0.1`, `localhost`) are strictly forbidden under `allow_listed` unless an explicit test-only switch (`VP_ALLOW_LOOPBACK_MOCK=1`) is set, protecting local stack services (Postgres, SeaweedFS, Temporal).

---

## 2. Sequence Architecture

The end-to-end production flow spans two approval gates and deterministic stage compilation:

```mermaid
sequenceDiagram
    autonumber
    actor Owner as Owner / Editor
    participant CP as Control Plane
    participant Temporal as Temporal Workflow
    participant APIQ as API Workers (LLM/TTS)
    participant CPUQ as Media CPU Workers (FFmpeg)
    participant DB as Postgres / S3 Store

    Owner->>CP: Submit Brief & Budget Cap
    CP->>DB: Freeze Profile Hashes & Reserve Budget
    CP->>Temporal: Start VideoProductionWorkflow

    rect rgb(240, 245, 255)
        note over Temporal,APIQ: Stage 1: Pre-Production & Planning
        Temporal->>APIQ: Research & Evidence Claims
        Temporal->>APIQ: Script Generation & Claim Review
        Temporal->>CPUQ: Shot Plan & Animatic Preview
        Temporal->>CP: Emit Approval 1 Bundle
        CP-->>Owner: Request Approval 1 (Script, Claims, Animatic)
        Owner->>CP: Approve Bundle (Signed Hash)
    end

    rect rgb(245, 255, 240)
        note over Temporal,CPUQ: Stage 2: Asset Production & Reconciliation
        Temporal->>APIQ: Final Narration & Word-Level Timings
        Temporal->>CPUQ: Reconcile Timings (Honor Pinned Inserts)
        par Parallel Asset Production
            Temporal->>APIQ: Retrieve Licensed Stock B-Roll
            Temporal->>CPUQ: Ingest & Analyze Owner Media
            Temporal->>APIQ: Generate AI Footage / Images
            Temporal->>CPUQ: Prepare Music Bed & SFX
        end
    end

    rect rgb(255, 250, 240)
        note over Temporal,CPUQ: Stage 3: Editorial Assembly & Review
        Temporal->>CPUQ: Compile Edit Plan to Canonical Timeline v1
        Temporal->>CPUQ: Derive 9:16 Format Timeline
        Temporal->>CPUQ: Render Proxy (16:9 & 9:16)
        Temporal->>CPUQ: Run Technical QC & Edit QC
        Temporal->>CP: Emit Approval 2 Bundle
        CP-->>Owner: Request Approval 2 (Proxy Video, QC Report)
        opt Review UI Editorial Tweaks
            Owner->>CP: Nudge Clip / Edit Caption
            CP->>DB: Spawn New Immutable Timeline Version
            CP->>DB: Invalidate Downstream Stages
        end
        Owner->>CP: Approve Bundle
    end

    rect rgb(255, 240, 245)
        note over Temporal,CPUQ: Stage 4: Master Render & Delivery
        Temporal->>CPUQ: Render Master (1920x1080 & 1080x1920)
        Temporal->>CPUQ: Master QC & Loudness Validation (-14 LUFS)
        Temporal->>APIQ: Dry-Run Publish Intent / Verifications
        Temporal->>DB: Settle Ledger & Finalize Job
    end
```

---

## 3. Deployment Architecture

Local deployment is hosted on Windows 11 with no Docker and no WSL. Services run directly under native Windows processes or via the Git Bash service stack controller.

```mermaid
graph TB
    subgraph Host Machine [Windows 11 Host: Intel i5-1245U, 32GB RAM]
        subgraph Python Runtime [uv Managed Virtualenv - Python 3.12]
            VpCLI[vp CLI / Review Server :8000]
            TemporalWorker[Temporal Worker Processes]
            Alembic[Alembic Migrations]
        end

        subgraph Local Service Stack [C:\Users\L14\tools\content-engine-stack]
            StackScript[stack.sh via Git Bash]
            PG[(PostgreSQL 16 :5432)]
            S3[(SeaweedFS S3 :9000)]
            TemporalSrv[Temporal Dev Server :7233 / UI :8233]
            FFmpegBin[FFmpeg 9.0.1 / FFprobe]
        end

        subgraph File System
            RepoRoot[video_pipeline Git Root]
            FontAssets[Noto Nastaliq Urdu VF Font]
            ArtifactStoreDir[Local Artifact Store Cache]
        end
    end

    VpCLI --> DB
    TemporalWorker --> TemporalSrv
    TemporalWorker --> PG
    TemporalWorker --> S3
    TemporalWorker --> FFmpegBin
    TemporalWorker --> FontAssets
```
