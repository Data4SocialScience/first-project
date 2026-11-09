"""Isolation-mode avatar comparison benchmark (brief §5.6, §6, §9 M5).

Evaluates avatar adapters against frozen, identical narration and timing inputs
across 20s, 40s, and 60s native takes in both 16:9 (landscape) and 9:16 (portrait).
Structurally incapable of publishing.
"""

from __future__ import annotations

import io
import json
import math
import struct
import time
import wave
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from vp.adapters.context import AdapterRunContext
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest, Lang
from vp.failures import FailureType, PipelineFailure
from vp.storage import ArtifactStore, FilesystemObjectStore


def generate_narration_audio(duration_s: float) -> bytes:
    """Generate valid 48kHz mono 16-bit PCM WAV audio for benchmark testing."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        n_samples = max(1, int(duration_s * 48000))
        raw_samples = bytearray(n_samples * 2)
        for i in range(n_samples):
            val = int(16000 * math.sin(2 * math.pi * 440 * (i / 48000)))
            struct.pack_into("<h", raw_samples, i * 2, val)
        wf.writeframes(raw_samples)
    return buf.getvalue()


def run_avatar_benchmark(
    adapter_ids: Sequence[str] = ("placeholder_avatar", "mock_external_avatar"),
    take_durations: Sequence[int] = (20, 40, 60),
    aspect_ratios: Sequence[str] = ("16:9", "9:16"),
    output_dir: Path | None = None,
    *,
    registry: AdapterRegistry | None = None,
    store: Any | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Run isolation-mode benchmark comparing candidate avatar adapters."""
    bench_dir = output_dir or (Path("artifacts") / "benchmark" / "avatar")
    bench_dir.mkdir(parents=True, exist_ok=True)

    if registry is None:
        registry = AdapterRegistry()
        registry.discover_entry_points()

    # Verify candidate adapters exist and bind to AVATAR capability
    for aid in adapter_ids:
        reg = registry.get(aid)
        if not reg:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED,
                f"Candidate avatar adapter {aid!r} is not registered",
            )

    if store is not None:
        obj_store = store
    else:
        store_dir = bench_dir / "objects"
        obj_store = FilesystemObjectStore(store_dir)

    from vp.db.session import make_engine, session_scope

    effective_db_path = db_path or (bench_dir / "benchmark.db")
    engine = make_engine(f"sqlite:///{effective_db_path}")

    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    root = Path(__file__).resolve().parents[3]
    cfg = AlembicConfig(str(root / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{effective_db_path}")
    alembic_command.upgrade(cfg, "head")

    results: list[dict[str, Any]] = []

    try:
        with session_scope(engine) as session:
            art_store = ArtifactStore(session, obj_store)

            for duration in take_durations:
                # Create frozen synthetic narration audio and timing map fixtures
                audio_bytes = generate_narration_audio(float(duration))
                audio_art = art_store.put(
                    tenant_id="bench_tenant",
                    job_id="bench_setup",
                    data=audio_bytes,
                    media_type="audio/wav",
                    adapter_id="frozen_input",
                    adapter_version="1.0.0",
                    exact_params={"duration_s": duration},
                )

                timing_json = json.dumps(
                    {
                        "duration_s": duration,
                        "words": [{"word": "sample", "start": 0.0, "end": 1.0}],
                    }
                ).encode("utf-8")
                timing_art = art_store.put(
                    tenant_id="bench_tenant",
                    job_id="bench_setup",
                    data=timing_json,
                    media_type="application/json",
                    adapter_id="frozen_input",
                    adapter_version="1.0.0",
                    exact_params={"duration_s": duration},
                )

                for ratio in aspect_ratios:
                    continuity_grp = f"bench_take_{duration}s_{ratio.replace(':', 'x')}"

                    req = AvatarRequest(
                        tenant_id="bench_tenant",
                        job_id=f"bench_setup_{duration}s_{ratio.replace(':', 'x')}",
                        narration_ref=ArtifactRef(
                            artifact_id=audio_art.artifact_id,
                            tenant_id=audio_art.tenant_id,
                            object_key=audio_art.object_key,
                            sha256=audio_art.sha256,
                            media_type=audio_art.media_type,
                            size_bytes=audio_art.size_bytes,
                        ),
                        timing_map_ref=ArtifactRef(
                            artifact_id=timing_art.artifact_id,
                            tenant_id=timing_art.tenant_id,
                            object_key=timing_art.object_key,
                            sha256=timing_art.sha256,
                            media_type=timing_art.media_type,
                            size_bytes=timing_art.size_bytes,
                        ),
                        language=Lang.ENGLISH,
                        duration_s=float(duration),
                        aspect_ratio=ratio,
                        framing="medium",
                        continuity_group=continuity_grp,
                    )

                    for aid in adapter_ids:
                        reg = registry.get(aid)
                        adapter_cls = reg.factory

                        from vp.adapters.context import StageContext

                        stage_ctx = StageContext(
                            tenant_id="bench_tenant",
                            job_id=f"bench_job_{aid}_{duration}s",
                            stage="avatar_eval",
                            store=art_store,
                            profile_hashes={},
                        )
                        ctx = AdapterRunContext(
                            stage_ctx=stage_ctx,
                            stage_run_id=f"run_bench_{aid}_{duration}s",
                        )
                        adapter = adapter_cls(ctx=ctx)

                        t0 = time.perf_counter()
                        out = adapter.execute(req)
                        wall_time = time.perf_counter() - t0

                        video_dict = out.get("video") or {}
                        art_id = video_dict.get("artifact_id", "")
                        size_bytes = video_dict.get("size_bytes", 0)

                        has_video = bool(art_id and size_bytes > 0)
                        adapter_status = str(out.get("status", "PASS")).upper()
                        status = "PASS" if (has_video and adapter_status == "PASS") else "FAIL"

                        results.append(
                            {
                                "adapter_id": aid,
                                "take_duration_s": duration,
                                "aspect_ratio": ratio,
                                "continuity_group": continuity_grp,
                                "wall_time_s": round(wall_time, 3),
                                "native_width": out.get("native_width"),
                                "native_height": out.get("native_height"),
                                "native_fps": out.get("native_fps"),
                                "audio_alignment_offset_s": out.get(
                                    "audio_alignment_offset_s", 0.0
                                ),
                                "artifact_id": art_id,
                                "size_bytes": size_bytes,
                                "watermark": out.get("watermark", "unknown"),
                                "status": status,
                            }
                        )
    finally:
        engine.dispose()

    report = {
        "benchmark": "avatar_isolation_comparison",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime()),
        "adapters_evaluated": list(adapter_ids),
        "takes_evaluated": list(take_durations),
        "aspect_ratios": list(aspect_ratios),
        "results": results,
        "takes": results,
    }

    report_path = bench_dir / "avatar_comparison.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_benchmark(
    registry: AdapterRegistry | None = None,
    store: Any | None = None,
    *,
    adapter_ids: Sequence[str] = ("placeholder_avatar", "mock_external_avatar"),
    take_durations: Sequence[int] = (20, 40, 60),
    aspect_ratios: Sequence[str] = ("16:9", "9:16"),
    output_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    return run_avatar_benchmark(
        adapter_ids=adapter_ids,
        take_durations=take_durations,
        aspect_ratios=aspect_ratios,
        output_dir=output_dir,
        registry=registry,
        store=store,
        db_path=db_path,
    )
