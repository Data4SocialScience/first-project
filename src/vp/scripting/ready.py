"""A script that was written and read before the video starts.

The owner reads the text first (1 January 2027), and then the video has to say exactly that text,
without paying for it a second time. `VP_READY_SCRIPT` names a file that `write_ready` made. The job
copies everything out of it at once, so it goes on without the file. Nothing in the file is trusted:
the last look (`ScriptStageEvidence`) reads every quote on its page again, as for any other script.

The file can also hold the "final" of the Script lead (the owner, 1 January 2027: "Once a lead
finalizes a response, there's no need to reassess it"). It belongs to exactly the title, opening
text, sentences and marks it was given for. Then a test video does not wait at approval 1 for marks
that are about the sound only. See `lead_final`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

from sqlalchemy import select

from vp.db.models import ArtifactRow
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex
from vp.storage import ArtifactStore

READY = "VP_READY_SCRIPT"
ADAPTER = "ready_script"
# In charge of the text and its fact check. Nobody else can call a script final.
LEAD = "Script lead"
# What the client asked for. Another wish needs another script.
WISHES = (
    "topic",
    "language",
    "script_style",
    "speaking_style",
    "audience_region",
    "target_duration_s",
    "presenter",
    "cta",
    "offer_facts",
    "time_sensitive",
)
_WITHOUT_A_WORD = {"speaking_style": "teacher", "presenter": "off"}


def _wishes(brief: Mapping[str, Any]) -> dict[str, Any]:
    wishes = {key: brief.get(key) or _WITHOUT_A_WORD.get(key, "") for key in WISHES}
    wishes["target_duration_s"] = float(wishes["target_duration_s"] or 0)
    return wishes


def write_ready(
    path: Path,
    brief: Mapping[str, Any],
    research: Mapping[str, Any],
    pages: Mapping[str, str],
    script: Mapping[str, Any],
) -> None:
    """`pages`: the text of each page under its identifier."""
    data = {
        "wishes": _wishes(brief),
        "research": dict(research),
        "pages": dict(pages),
        "script": dict(script),
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def exact_text(script: Mapping[str, Any]) -> str:
    """The fingerprint of what the video says and shows as text, with everything marked in it."""
    return canonical_hash(
        {
            "title": script.get("title", ""),
            "opening_text": script.get("opening_text", ""),
            "lines": [line["text"] for p in script["segments"] for line in p["sentences"]],
            "for_readers": script.get("for_readers") or [],
            "style_only": script.get("style_only") or [],
        }
    )


def beyond_style(script: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The marks that only a person may let pass: everything not known to be about the sound only.

    A script from before 1 January 2027 does not say what its marks are about, so all of them wait.
    """
    style = set(script.get("style_only") or [])
    return [dict(m) for m in script.get("for_readers") or [] if m.get("item_id") not in style]


class LeadFinal(NamedTuple):
    at: str
    # Why it does not count for this text, or nothing when it does.
    problem: str


def _judged(word: Any, script: Mapping[str, Any]) -> LeadFinal:
    if not isinstance(word, dict) or word.get("by") != LEAD or not word.get("at"):
        return LeadFinal("", f"it does not say that the {LEAD} gave it, and when")
    at = str(word["at"])
    if word.get("text") != exact_text(script):
        return LeadFinal(at, "the text or its marks changed after it")
    if others := beyond_style(script):
        why = "; ".join(str(mark.get("reason", "")) for mark in others)
        return LeadFinal(at, f"not every mark is about the style only: {why}")
    return LeadFinal(at, "")


def _opened(path: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    try:
        data = dict(json.loads(path.read_text(encoding="utf-8")))
        script = dict(data["script"])
        return data, script, exact_text(script)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise _refuse("the file cannot be read", file=str(path), error=str(exc)) from exc


def final_in(path: Path) -> tuple[dict[str, Any], LeadFinal | None]:
    """The script in this file, and the "final" it holds. Changes nothing."""
    data, script, _ = _opened(path)
    return script, _judged(data["final"], script) if "final" in data else None


def say_final(path: Path, by: str) -> None:
    """The Script lead calls the text in this file final, with the marks it has now."""
    if by != LEAD:
        raise _refuse(f"only the {LEAD} is in charge of the text and can call it final", by=by)
    data, _, text = _opened(path)
    data["final"] = {
        "by": by,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "text": text,
    }
    new = path.with_name(path.name + ".new")
    new.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(new, path)


def lead_final(
    store: ArtifactStore, tenant_id: str, job_id: str, script: Mapping[str, Any]
) -> LeadFinal | None:
    """The Script lead's "final" that came with the ready script, or None when there is none.

    `script`: what the job is about to say. Repaired or changed since the "final", it is another text.
    """
    kept = _saved(store, tenant_id, job_id).get("final")
    if kept is None:
        return None
    return _judged(json.loads(store.get_bytes(kept).decode("utf-8")), script)


def _refuse(why: str, **detail: Any) -> PipelineFailure:
    return PipelineFailure(
        FailureType.USER_INPUT, f"The ready script cannot be used: {why}", detail
    )


def _saved(store: ArtifactStore, tenant_id: str, job_id: str) -> dict[str, str]:
    rows = store.session.scalars(
        select(ArtifactRow)
        .where(
            ArtifactRow.tenant_id == tenant_id,
            ArtifactRow.job_id == job_id,
            ArtifactRow.adapter_id == ADAPTER,
        )
        .order_by(ArtifactRow.created_at)
    )
    return {str(row.params_json.get("holds")): row.artifact_id for row in rows.all()}


def _taken(store: ArtifactStore, tenant_id: str, job_id: str) -> tuple[str, str] | None:
    found = _saved(store, tenant_id, job_id)
    return (found["research"], found["script"]) if {"research", "script"} <= set(found) else None


def ready_script(
    store: ArtifactStore,
    tenant_id: str,
    job_id: str,
    brief: Mapping[str, Any],
    steps: set[str],
    *,
    new_way: bool,
) -> tuple[str, str] | None:
    """The artifact ids of research and script, or None when this job writes its own.

    `steps`: what the job has done so far. A job that began to write its own script keeps to it.
    """
    taken = _taken(store, tenant_id, job_id)
    name = os.environ.get(READY, "").strip()
    if taken is None and (not name or "script_plan" in steps):
        return None
    if not new_way:
        raise _refuse("it belongs to the new way of writing; set VP_SCRIPT_STAGE=new")
    if taken is not None:
        return taken
    try:
        data = json.loads(Path(name).read_text(encoding="utf-8"))
        wishes, research = dict(data["wishes"]), dict(data["research"])
        pages, script = dict(data["pages"]), dict(data["script"])
        sources = [dict(source) for source in research["sources"]]
        names = [str(source["identifier"]) for source in sources]
        spoken = [line["text"] for part in script["segments"] for line in part["sentences"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise _refuse("the file cannot be read", file=name, error=str(exc)) from exc
    asked = _wishes(brief)
    if other := [key for key in WISHES if wishes.get(key) != asked[key]]:
        raise _refuse(f"it was written for another wish ({', '.join(other)})", differs=other)
    if not spoken or not set(names) <= set(pages):
        raise _refuse("it holds no sentence, or the text of a page is missing")

    def save(holds: str, body: str, media_type: str) -> str:
        return store.put(
            tenant_id=tenant_id,
            job_id=job_id,
            data=body.encode("utf-8"),
            media_type=media_type,
            adapter_id=ADAPTER,
            adapter_version="1.0.0",
            exact_params={"holds": holds},
        ).artifact_id

    for source, page in zip(sources, names, strict=True):
        text = str(pages[page])
        if source.get("content_sha256") != sha256_hex(text.encode("utf-8")):
            raise _refuse("the text of a page was changed", page=source.get("url"))
        source["excerpt_ref"] = store.ref_dict(save("page", text, "text/plain; charset=utf-8"))
    kept = json.dumps({**research, "sources": sources}, ensure_ascii=False)
    words = json.dumps(script, ensure_ascii=False)
    if "final" in data:  # before the script: a job that has the script then has this, too
        save("final", json.dumps(data["final"], ensure_ascii=False), "application/json")
    return save("research", kept, "application/json"), save("script", words, "application/json")
