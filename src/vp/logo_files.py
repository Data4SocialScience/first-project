"""The genuine logo files for the companies that the film names, saved as a part of the film.

Visuals finds them (`vp.visuals.logos.find_logo`). A logo is used only when the spoken word is one
of the names of the company that was found, so that a mix-up never shows a wrong company."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from importlib import import_module
from typing import Any

import cv2
import numpy as np

from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.observability import get_logger
from vp.recipes import tokens

_logger = get_logger(__name__)
MOSTLY_WHITE = 0.35
_LIMITS = (FailureType.POLICY_BLOCKED, FailureType.BUDGET_BLOCKED)  # also the kill switch


def _finder(run_id: str) -> Callable[..., Any] | None:
    """Every logo is fetched once and kept on this PC, because its source allows few requests."""
    try:
        logos = import_module("vp.visuals.logos")
        find, way_out = logos.find_logo, logos.web
    except (ImportError, AttributeError):  # names stand in letters until it is there
        return None
    return partial(find, fetch=way_out(run_id), kept_in=shared.path().parent / "logos")


def _plate(png: bytes) -> str:
    """Logos are made for a white ground; only one that is largely white itself needs a dark one."""
    picture = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    if picture is None or picture.ndim != 3 or picture.shape[2] != 4:
        return "light"
    seen = picture[picture[..., 3] > 128][:, :3].min(axis=1)
    return "dark" if seen.size and float((seen > 215).mean()) > MOSTLY_WHITE else "light"


def _is_called(spoken: str, names: Any) -> bool:
    word = "".join(tokens(spoken))
    return bool(word) and word in {"".join(tokens(str(n))) for n in names}


def with_logo_files(
    scenes: list[dict[str, Any]], direction: dict[str, Any], ctx: Any, adapter: Any,
    find: Callable[..., Any] | None = None,
) -> None:  # fmt: skip
    """Give every logo in the edit plan its file. Without one the name stands there in letters, and
    inside another scene, where the name is read or heard anyway, nothing."""
    find = find or _finder(str(ctx.extra.get("run_id") or ctx.job_id))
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
        if genuine is not None and not _is_called(
            name, (genuine.name, *getattr(genuine, "also_called", ()))
        ):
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
            logo |= {"artifact": art, "plate": _plate(genuine.png)}
            entry |= {"shown": "genuine logo", "source_url": genuine.source_url}
        elif moment["kind"] != "logo":
            del moment["logo"]
            entry["shown"] = "nothing"
        record.append(entry)
    if record:
        direction["logos"] = record
