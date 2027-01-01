"""The genuine logo files for the companies that the film names, saved as a part of the film.

Visuals finds them (`vp.visuals.logos.find_logo`). A logo is used only when the spoken word is one
of the names of the company that was found, so that a mix-up never shows a wrong company."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.observability import get_logger
from vp.recipes import tokens

_logger = get_logger(__name__)
_LIMITS = (FailureType.POLICY_BLOCKED, FailureType.BUDGET_BLOCKED)  # also the kill switch


def _finder() -> Callable[..., Any] | None:
    try:
        finder: Callable[..., Any] = import_module("vp.visuals.logos").find_logo
    except (ImportError, AttributeError):  # names stand in letters until it is there
        return None
    return finder


def _is_called(spoken: str, names: Any) -> bool:
    word = "".join(tokens(spoken))
    return bool(word) and word in {"".join(tokens(str(n))) for n in names}


def with_logo_files(
    scenes: list[dict[str, Any]], direction: dict[str, Any], ctx: Any, adapter: Any,
    find: Callable[..., Any] | None = None,
) -> None:  # fmt: skip
    """Give every logo in the edit plan its file. Without one the name stands there in letters, and
    inside another scene, where the name is read or heard anyway, nothing."""
    find = find or _finder()
    found: dict[str, Any] = {}
    record: list[dict[str, Any]] = []
    for graphic in [g for s in scenes for g in s.get("graphics") or []]:
        moment = graphic.get("moment") or {}
        logo = moment.get("logo")
        if not logo:
            continue
        name, company = logo["name"], logo.get("company") or logo["name"]
        if company not in found:
            found[company] = None
            try:
                found[company] = find(company, about=logo.get("about", "")) if find else None
            except Exception as exc:  # a missing logo never stops a film, the run's limits do
                if isinstance(exc, PipelineFailure) and exc.failure_type in _LIMITS:
                    raise
                _logger.warning("logos.not_found", company=company, reason=str(exc)[:200])
        genuine = found[company]
        if genuine is not None and not _is_called(name, (genuine.name, *genuine.also_called)):
            _logger.warning("logos.other_company", spoken=name, found=genuine.name)
            genuine = None
        entry = {"name": name, "company": company, "shown": "name in letters"}
        if genuine is not None:
            art = ctx.write_artifact(
                genuine.png,
                media_type="image/png",
                synthetic=False,
                adapter_id=adapter.adapter_id,
                adapter_version=adapter.version,
                exact_params={"logo_of": genuine.name, "source_url": genuine.source_url},
            )
            art = art if isinstance(art, dict) else art.model_dump(mode="json")
            light = genuine.is_dark or genuine.has_ground
            logo |= {"artifact": art, "plate": "light" if light else "dark"}
            entry |= {"shown": "genuine logo", "source_url": genuine.source_url}
        elif moment["kind"] != "logo":
            del moment["logo"]
            entry["shown"] = "nothing"
        record.append(entry)
    if record:
        direction["logos"] = record
