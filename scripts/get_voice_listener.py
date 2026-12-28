"""Install the program that listens to every recording (docs/VOICE.md, part 4).

    uv run python scripts/get_voice_listener.py E:/content-engine/models

Downloads 3.1 GB from huggingface.co and about 0.2 GB of programs from pypi.org into
<folder>/listener. Nothing is added to the project itself. Free, no account, no key.
At the end it hears one second of sound. Only then is `ready.json` written, and without
that file the voice step does not use the folder.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
import wave
from pathlib import Path

MODEL = "Systran/faster-whisper-large-v3"
REVISION = "edaa852ec7e145841d8ffdb056a99866b5f0a478"
LICENCE = "MIT (model and program); the original Whisper large-v3 is Apache 2.0"
# av 19 no longer fits this faster-whisper. The date keeps every other package as tested.
PROGRAM = ["faster-whisper==1.2.1", "av==16.0.1"]
PACKAGES_UNTIL = "2026-12-28"
WORKER = Path(__file__).resolve().parents[1] / "src" / "vp" / "voice" / "listen_worker.py"
# Size in bytes, and the SHA-256 that the model page shows (only for its large file).
FILES: dict[str, tuple[int, str | None]] = {
    "README.md": (2052, None),
    "config.json": (2394, None),
    "preprocessor_config.json": (340, None),
    "tokenizer.json": (2480617, None),
    "vocabulary.json": (1068114, None),
    "model.bin": (
        3087284237,
        "69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1",
    ),
}


def fingerprint(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch(name: str, target: Path) -> str:
    """Download one file, or keep a complete one. Returns its SHA-256."""
    size, expected = FILES[name]
    if not target.is_file() or target.stat().st_size != size:
        partial = target.with_suffix(target.suffix + ".part")
        have = partial.stat().st_size if partial.is_file() else 0
        request = urllib.request.Request(
            f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}",
            headers={"Range": f"bytes={have}-"} if have else {},
        )
        with urllib.request.urlopen(request, timeout=60) as reply:
            go_on = have and reply.status == 206
            with partial.open("ab" if go_on else "wb") as handle:
                while block := reply.read(1 << 20):
                    handle.write(block)
        if partial.stat().st_size != size:
            sys.exit(f"{name} is not complete yet. Start this again; it goes on where it stopped.")
        partial.replace(target)
    found = fingerprint(target)
    if expected and found != expected:
        target.unlink()
        sys.exit(f"{name} is not the file that was checked. It is removed; start this again.")
    return found


def try_it(python: Path, model: Path) -> None:
    """Hear one silent second with the real program, started as the voice step starts it."""
    with tempfile.TemporaryDirectory() as folder:
        sound = Path(folder) / "second.wav"
        with wave.open(str(sound), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(24000)
            handle.writeframes(bytes(48000))
        done = subprocess.run(
            [str(python), "-P", str(WORKER), str(model)],
            input=json.dumps({"path": str(sound), "language": "en"}) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    if '"words"' not in done.stdout:
        sys.exit(f"The listener does not work: {(done.stdout + done.stderr)[-600:]}")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1]).resolve() / "listener"
    model = folder / "faster-whisper-large-v3"
    model.mkdir(parents=True, exist_ok=True)
    (folder / "ready.json").unlink(missing_ok=True)

    python = Path(".venv") / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not (folder / python).is_file():
        subprocess.run(["uv", "venv", "--python", "3.12", str(folder / ".venv")], check=True)
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            str(folder / python),
            "--only-binary",
            ":all:",
            "--exclude-newer",
            PACKAGES_UNTIL,
            *PROGRAM,
        ],
        check=True,
    )
    files = {}
    for name, (size, _) in FILES.items():
        print(f"{name} ({size / 1e6:.0f} MB)", flush=True)
        files[name] = {"bytes": size, "sha256": fetch(name, model / name)}
    print("Trying it", flush=True)
    try_it(folder / python, model)
    ready = {
        "python": python.as_posix(),
        "model": model.name,
        "source": f"https://huggingface.co/{MODEL}/tree/{REVISION}",
        "licence": LICENCE,
        "program": PROGRAM,
        "files": files,
    }
    (folder / "ready.json").write_text(json.dumps(ready, indent=2), encoding="utf-8")
    print(f"Ready: {folder}")


if __name__ == "__main__":
    main()
