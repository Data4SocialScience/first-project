"""The script part of a real video, through the real pipeline: one sentence in, a script out.

    uv run python -m tests.script_eval.script_part                             # free: the plan
    uv run python -m tests.script_eval.script_part --paid --run-id ID --out DIR   # paid

It researches, writes, checks, repairs and asks the editor, exactly as in a video, and stops
where a person would approve. There is no voice and there are no pictures. The paid run needs
the approval file ID and the shared spend record. `script.md` is for a reader; `story.md` shows
every version, what the fact check refused and what the editor said. Nothing here approves
anything.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.cli import _apply_job_text_profile
from vp.db.base import Base
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.providers import PROVIDER_ADAPTERS
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[2]
PROFILE, STYLE = "openai_elevenlabs_pixabay", "task15_news"  # as in the first test video
TOPIC = "the impact of AI on society"


def the_brief(language: str, topic: str = TOPIC) -> dict[str, Any]:
    """The brief of the first test video, but as an ordinary job: it waits at approval 1."""
    return {
        "topic": topic,
        "language": language,
        "format": "long_form",
        "target_duration_s": 60.0,
        "script_style": "explainer",
        "audience_region": "Pakistan" if language == "ur" else "",
        "time_sensitive": False,
        "strict_checks": True,
    }


def story(store: FilesystemObjectStore, folder: Path) -> tuple[str, str]:
    """Every saved step in order, and the last script as a reader would hear it."""
    lines, last = [], ""
    files = sorted((folder / "objects" / "tenant_default").glob("art_*"), key=_when)
    for file in files:
        try:
            data = json.loads(file.read_bytes())
        except ValueError:
            continue  # a saved web page
        if not isinstance(data, dict):
            continue
        if data.get("segments"):
            texts = [str(s.get("text") or "") for s in data["segments"]]
            last = "\n\n".join(texts)
            lines.append(f"\n## Script, {sum(map(len, texts))} characters\n\n{last}\n")
        elif "sources" in data:
            titles = [str(s.get("title") or s.get("url")) for s in data["sources"]]
            lines.append("\n## Pages\n\n" + "\n".join(f"- {title}" for title in titles))
        elif "claim_map" in data:
            refused = [
                c for c in data["claim_map"] if c["status"] in ("unsupported", "conflicting")
            ]
            lines.append(
                f"\n## Fact check: {len(data['claim_map'])} read, {len(refused)} refused\n"
            )
            lines += [f"- {c['statement']} | {c.get('note') or ''}" for c in refused]
        elif "verdict" in data:
            lines.append(f"\n## Editor: {data['verdict']} {data.get('rubric_scores') or ''}\n")
            lines += [f"- {reason}" for reason in data.get("reasons") or ()]
    return "\n".join(lines), last


def _when(file: Path) -> tuple[int, str]:
    return file.stat().st_mtime_ns, file.name


def run(
    run_id: str, out: Path, language: str, profile_name: str = PROFILE, topic: str = TOPIC
) -> dict[str, Any]:
    from vp.ledger import shared

    out.mkdir(parents=True, exist_ok=False)
    _apply_job_text_profile(profile_name)
    registry = AdapterRegistry()
    registry.discover_entry_points()  # the same steps as `vp run`
    for name, cls in {**BUILTIN_ADAPTERS, **PROVIDER_ADAPTERS}.items():
        if name not in registry._by_id:
            registry.register(cls.manifest(), cls)
    store = FilesystemObjectStore(out / "objects")
    engine = make_engine(f"sqlite:///{(out / 'job.db').as_posix()}")
    Base.metadata.create_all(engine)
    config = ROOT / "config"
    profile = load_stack_profile(config / "profiles" / f"{profile_name}.yaml")
    before = shared.status(400, 300)["total_minor"]
    log: dict[str, Any] = {"run_id": run_id, "language": language, "topic": topic}
    try:
        with session_scope(engine) as session:
            session.add(
                Job(id=run_id, tenant_id="tenant_default", state="created", language=language)
            )
        with session_scope(engine) as session:
            paths = PipelinePaths(work_dir=out, font_dir=config / "fonts")
            report = OfflinePipeline(session, registry, store, paths).run(
                brief=the_brief(language, topic),
                owner_inserts=[],
                style=load_style_profile(config / "style_profiles" / f"{STYLE}.yaml"),
                auto_approve=False,
                existing_job_id=run_id,
                stack_profile=profile,
            )
        log["result"] = report.status
    except PipelineFailure as failure:
        log["result"] = f"{failure.failure_type.value}: {failure.message}"
    finally:
        engine.dispose()
        log["cents_booked"] = shared.status(400, 300)["total_minor"] - before
        told, last = story(store, out)
        (out / "story.md").write_text(f"# {run_id}\n{told}\n", encoding="utf-8")
        (out / "script.md").write_text(f"{last}\n", encoding="utf-8")
        (out / "log.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return log


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--paid", action="store_true", help="really call the models")
    parser.add_argument("--run-id", default="", help="name of the approval file")
    parser.add_argument("--language", choices=("ur", "en"), default="ur")
    parser.add_argument("--topic", default=TOPIC)
    parser.add_argument("--out", type=Path, help="a new folder outside the repository")
    args = parser.parse_args()
    if not args.paid:
        print(json.dumps(the_brief(args.language, args.topic), ensure_ascii=False, indent=2))
        print("Research, script, fact check, editor. No voice, no pictures. Nothing was sent.")
        return 0
    if not args.run_id or args.out is None:
        parser.error("--paid needs --run-id and --out")
    log = run(args.run_id, args.out, args.language, topic=args.topic)
    print(json.dumps(log, ensure_ascii=True, indent=2))
    return 0 if log["result"] == "waiting_approval" else 1


if __name__ == "__main__":
    raise SystemExit(main())
