"""Bind an explicitly supplied whole-narration scene to the normal avatar stage."""

import json
from pathlib import Path
from typing import Any

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


def bind_backend_config(options: dict[str, Any]) -> dict[str, Any]:
    """Make mutable backend configuration part of the stage cache identity."""
    try:
        raw = Path(options["backend_config"]).read_bytes()
        config = json.loads(raw)
        if not isinstance(config, dict) or config.get("kind") not in ("fake", "hf-jobs"):
            raise ValueError("Unsupported backend")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Invalid lip-sync backend configuration"
        ) from exc
    return {**options, "backend_sha256": sha256_hex(raw)}


def bind_lipsync_inputs(request: AvatarRequest, options: Any, store: Any) -> AvatarRequest:
    """Import the presenter only after checking the canonical narration binding.

    This performs local intake only. Provider approval, budget and verified output
    checks remain owned by LipsyncAvatarAdapter and the avatar package.
    """
    if isinstance(options, dict) and "photo" in options:
        from vp.adapters.lipsync_photo import bind_photo_source

        options = bind_photo_source(request.duration_s, options)
    if isinstance(options, dict) and request.duration_s > 45 and "request_path" not in options:
        from vp.adapters.lipsync_batch import bind_batch

        return bind_batch(request, options, store)
    if isinstance(options, dict) and "request_path" not in options:
        from vp.adapters.lipsync_preparation import prepare_lipsync_options

        options = prepare_lipsync_options(request, options, store)
    required = (
        "package_root",
        "package_python",
        "request_path",
        "backend_config",
        "store_root",
        "bridge_record",
        "identity",
    )
    if not isinstance(options, dict) or any(
        not isinstance(options.get(key), str) or not options[key].strip() for key in required
    ):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "The lipsync_avatar binding requires brief.lipsync scene configuration",
        )
    try:
        local = json.loads(Path(options["request_path"]).read_text(encoding="utf-8"))
        scenes = local["scenes"]
        if not isinstance(scenes, list) or len(scenes) != 1:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED, "Exactly one whole-narration lip-sync scene required"
            )
        scene = scenes[0]
        audio = Path(scene["delivery_audio"]).read_bytes()
        source = Path(scene["source"]).read_bytes()
        if (
            scene["audio_sha256"] != request.narration_ref.sha256
            or sha256_hex(audio) != request.narration_ref.sha256
            or sha256_hex(source) != scene["source_sha256"]
        ):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Lip-sync scene does not match presenter or canonical narration",
            )
        if not 0 < request.duration_s <= 45:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED, "Whole-narration lip-sync supports at most 45 seconds"
            )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Invalid or unreadable lip-sync scene inputs"
        ) from exc
    options = bind_backend_config(options)
    row = store.put(
        tenant_id=request.tenant_id,
        job_id=request.job_id,
        data=source,
        media_type="video/mp4",
        synthetic=False,
        adapter_id="owner_intake",
        adapter_version="1.0.0",
    )
    reference = ArtifactRef.model_validate(store.ref_dict(row.artifact_id))
    return request.model_copy(
        update={
            "identity_refs": (reference,),
            "params": {**request.params, "lipsync": dict(options)},
        }
    )
