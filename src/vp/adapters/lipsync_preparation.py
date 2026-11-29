"""Create a local engine request from canonical pipeline audio, without rendering."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from vp.contracts.capabilities import AvatarRequest
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


def package_python_executable(path: str | Path) -> str:
    """Absolute package interpreter path without following venv symlinks.

    ``Path.resolve()`` follows ``.venv/bin/python`` to the base CPython binary and
    drops site-packages, so ``python -m lipsync`` fails with ModuleNotFoundError.
    """
    return str(Path(path).expanduser().absolute())


def verify_engine_checkout(options: dict[str, Any]) -> str:
    """Reject incompatible or modified paid-engine source before any dispatch."""
    pin = json.loads(
        (Path(__file__).resolve().parents[3] / "config/lipsync_engine.json").read_text()
    )["commit"]
    root = Path(options["package_root"]).resolve()
    try:
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
        clean = (
            subprocess.run(
                ["git", "-C", str(root), "diff", "--quiet", "HEAD", "--", "src/lipsync"],
                capture_output=True,
                timeout=10,
                check=False,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise PipelineFailure(
            FailureType.NOT_SUPPORTED, "Cannot verify pinned Avatar checkout"
        ) from exc
    if head != pin or not clean:
        raise PipelineFailure(
            FailureType.NOT_SUPPORTED,
            f"Avatar engine must use clean pinned commit {pin}; found {head}. "
            "Portrait support depends on the Avatar integration PR.",
        )
    try:
        installed = subprocess.run(
            [
                package_python_executable(options["package_python"]),
                "-c",
                "import pathlib,lipsync; print(pathlib.Path(lipsync.__file__).resolve())",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        ).stdout.strip()
    except (OSError, KeyError, subprocess.SubprocessError) as exc:
        raise PipelineFailure(
            FailureType.NOT_SUPPORTED, "Cannot verify Avatar interpreter"
        ) from exc
    if Path(installed) != root / "src/lipsync/__init__.py":
        raise PipelineFailure(
            FailureType.NOT_SUPPORTED, "Avatar interpreter imports a different checkout"
        )
    return head


def _snapshot(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Existing lip-sync input changed")
    else:
        with path.open("xb") as handle:
            handle.write(data)


def prepare_lipsync_options(
    request: AvatarRequest, options: dict[str, Any], store: Any
) -> dict[str, Any]:
    required = (
        "package_root",
        "package_python",
        "backend_config",
        "store_root",
        "work_dir",
        "source",
        "source_sha256",
    )
    if any(not isinstance(options.get(k), str) or not options[k].strip() for k in required):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "Automatic lip-sync preparation requires source and local package/work paths",
        )
    if not isinstance(options.get("limits"), dict):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "Explicit lip-sync limits are required; they grant no spending authority",
        )
    if request.narration_ref.media_type != "audio/wav" or not 0 < request.duration_s <= 45:
        raise PipelineFailure(
            FailureType.NOT_SUPPORTED,
            "Automatic whole-narration preparation requires WAV audio of at most 45 seconds",
        )
    audio = store.get_bytes(request.narration_ref.artifact_id)
    if sha256_hex(audio) != request.narration_ref.sha256:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Canonical narration bytes changed")
    try:
        if sha256_hex(Path(options["source"]).read_bytes()) != options["source_sha256"]:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Presenter source hash changed")
        backend = json.loads(Path(options["backend_config"]).read_text(encoding="utf-8"))
        if backend.get("kind") == "hf-jobs":
            verify_engine_checkout(options)
        work = Path(options["work_dir"]).resolve() / request.job_id
        work.mkdir(parents=True, exist_ok=True)
        audio_path, limits_path = work / "narration.wav", work / "limits.json"
        _snapshot(audio_path, audio)
        _snapshot(limits_path, json.dumps(options["limits"], sort_keys=True).encode())
        request_path = work / "request.json"
        command = [
            package_python_executable(options["package_python"]),
            "-m",
            "lipsync",
            "--ffmpeg",
            backend["ffmpeg"],
            "--ffprobe",
            backend["ffprobe"],
            "create-request",
            "--source",
            str(Path(options["source"]).resolve()),
            "--source-sha256",
            options["source_sha256"],
            "--audio",
            str(audio_path),
            "--audio-sha256",
            request.narration_ref.sha256,
            "--source-start",
            str(options.get("source_start_s", "0")),
            "--request-path",
            str(request_path),
            "--output-dir",
            str(work / "delivery"),
            "--limits-file",
            str(limits_path),
        ]
        completed = subprocess.run(
            command, cwd=Path(options["package_root"]).resolve(), capture_output=True, timeout=60
        )
        if completed.returncode:
            detail = (
                (completed.stderr or completed.stdout or b"")
                .decode("utf-8", errors="replace")
                .strip()
            )
            if len(detail) > 800:
                detail = detail[:800] + "…"
            raise PipelineFailure(
                FailureType.USER_INPUT,
                "Local avatar request creation failed; inspect inputs and package version"
                + (f": {detail}" if detail else ""),
            )
        result = json.loads(completed.stdout)
        intake_path = Path(result["intake_record"]).resolve()
        if (
            not re.fullmatch(r"[0-9a-f]{64}", result["identity"])
            or Path(result["request_path"]).resolve() != request_path
            or intake_path != request_path.with_suffix(".intake.json")
            or not intake_path.is_file()
            or sha256_hex(request_path.read_bytes()) != result["request_sha256"]
        ):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "Unexpected local request identity or path"
            )
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Cannot prepare local lip-sync scene inputs"
        ) from exc
    return {
        **options,
        "request_path": str(request_path),
        "identity": result["identity"],
        "bridge_record": str(work / "bridge.json"),
        "intake_record": str(intake_path),
        "approval_id": options.get("approval_id")
        or (
            request.job_id
            + "__avatar__"
            + str(backend.get("execution_attempt_id") or result["identity"])
        ),
    }
