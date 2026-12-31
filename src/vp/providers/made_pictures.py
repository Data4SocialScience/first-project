"""Still pictures made by a cheap picture model through OpenRouter, booked before they are sent.

The price is fixed for each picture, whatever its size. Each order is one booked call. Its answer
is saved like every paid answer, so a video that stopped and goes on gets the same picture again
without paying. The number of orders for a video is limited in the spend record itself
(`vp.visuals.made.MOST`), and their cost counts in the limit of all picture questions.

The file is kept as it arrives: makers forbid removing the marks in it that say it is made by AI.
"""

from __future__ import annotations

import base64
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.contracts.base import Capability
from vp.contracts.capabilities import StockCandidate
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger import booking
from vp.ledger.estimate import openrouter_minor
from vp.observability import get_logger
from vp.providers import openrouter
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret
from vp.visuals import picture_questions
from vp.visuals.made import MOST, Order

ADAPTER = "openrouter_pictures"  # its name in the profile
PROVIDER = "made"  # the name of the source in the finished film
LICENCE = "AI-made picture"
AT_ONCE = 4
_LEAST_WIDTH = 1000
_KINDS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG", "image/png"), (b"RIFF", "image/webp"))
_KEY = "picture-made"  # exact costs are added up, as for all keys with `picture-`

_logger = get_logger("vp.providers.made_pictures")


@dataclass(frozen=True)
class Maker:
    provider: str  # the only one that may answer
    dollars: float  # for one picture, OpenRouter's list of 31 December 2026
    size: dict[str, str] = field(default_factory=dict)


# No model whose maker does not offer it in our region: OpenRouter's terms (5.7) forbid it.
MAKERS = {
    "recraft/recraft-v4.1-flash-v2": Maker("recraft", 0.007),
    "black-forest-labs/flux-3-image-klein": Maker(
        "black-forest-labs", 0.014, {"resolution": "2K", "output_format": "jpeg"}
    ),
}


class OpenRouterPictures:
    """Names the picture model in a profile. The pictures are made in the picture step."""

    adapter_id = ADAPTER
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.IMAGE_GENERATION,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes="Remote picture model",
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=("OPENROUTER_API_KEY",),
            synthetic_output=True,
            network=NetworkPolicy(
                allowed_hosts=get_provider_config(openrouter.PROVIDER).allowed_hosts,
                redirect_policy="deny",
                data_retention="none allowed: only makers that do not keep the order",
                owner_media_leaves_machine=False,
            ),
        )

    def __init__(self, ctx: Any = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        raise PipelineFailure(
            FailureType.FATAL, "Made pictures are ordered in the picture step, shot by shot"
        )


def maker_of(model: str) -> Maker:
    if model not in MAKERS:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED, f"No picture model with a known price: {model or 'none'}"
        )
    return MAKERS[model]


def make(
    ctx: Any,
    orders: Sequence[Order],
    attempt: int,
    *,
    model: str,
    scenes: dict[str, dict[str, Any]],
    aspect_ratio: str,
    adapter_id: str,
    adapter_version: str,
) -> dict[str, StockCandidate]:
    """The pictures that could be made. What is missing was refused, lost or over the limit."""
    maker_of(model)
    if not orders:
        return {}

    def one(order: Order) -> tuple[bytes, str] | None:
        return _picture(ctx, order, attempt, model=model, aspect_ratio=aspect_ratio)

    first, *others = orders  # a refusal of the first one is not repeated for all
    data = {first.shot: one(first)}
    if data[first.shot] is not None and others:
        with ThreadPoolExecutor(min(AT_ONCE, len(others))) as pool:
            waiting = {o.shot: pool.submit(copy_context().run, one, o) for o in others}
            data |= {shot: job.result() for shot, job in waiting.items()}
    found: dict[str, StockCandidate] = {}
    for order in orders:
        if got := data.get(order.shot):
            picture, kind = got
            scene = scenes[order.shot]
            params = {"model": model, "scene_id": order.shot, "order": order.prompt}
            art = ctx.write_artifact(
                picture,
                media_type=kind,
                adapter_id=adapter_id,
                adapter_version=adapter_version,
                exact_params=params,
                synthetic=True,
            )
            found[order.shot] = StockCandidate(
                clip=art,
                clip_ref=art,
                preview_ref=art,
                provider=PROVIDER,
                licence_type=LICENCE,
                attribution_required=False,
                retrieval_date=datetime.now(UTC).isoformat(),
                duration_s=6,
                query=order.text,
                provider_clip_id=f"made-{sha256_hex(picture)[:16]}",
                scene_id=order.shot,
                media_kind="photo",
                subject=str(scene.get("main_subject") or ""),
                context=str(scene.get("context") or ""),
                sentence=str(scene.get("sentence") or ""),
                requested_shot_size=str(scene.get("shot_size") or ""),
                actual_shot_size=str(scene.get("shot_size") or "") or None,
                grade="good",
            )
    return found


@booking.one_at_a_time
def _orders_so_far(client: ProviderHTTPClient, job_id: str, key: str) -> int:
    """Orders of this video in the spend record, without this one. A refused one is none."""
    ledger = client._get_ledger()
    if ledger is None:
        return 0
    from sqlalchemy import func, select

    from vp.db.models import LedgerEntry

    return int(
        ledger.session.scalar(
            select(func.count())
            .select_from(LedgerEntry)
            .where(
                LedgerEntry.job_id == job_id,
                LedgerEntry.provider_id == openrouter.PROVIDER,
                LedgerEntry.idempotency_key.like(f"{_KEY}%"),
                LedgerEntry.idempotency_key.not_like(f"{key}%"),
                LedgerEntry.state.not_in(("FAILED", "RELEASED")),
            )
        )
        or 0
    )


def _picture(
    ctx: Any, order: Order, attempt: int, *, model: str, aspect_ratio: str
) -> tuple[bytes, str] | None:
    maker = MAKERS[model]
    run_id = ctx.extra.get("run_id") or ctx.job_id
    cfg = get_provider_config(openrouter.PROVIDER)
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="deny",
        run_id=run_id,
        transport=ctx.extra.get("http_transport"),
    )
    body = {
        "model": model,
        "prompt": order.prompt,
        "n": 1,
        "aspect_ratio": aspect_ratio or "16:9",
        **maker.size,
        "provider": {
            "only": [maker.provider],
            "allow_fallbacks": False,
            "data_collection": "deny",
        },
    }
    asked = sha256_hex(repr([model, order.prompt, aspect_ratio, order.shot, attempt]).encode())
    key = f"{_KEY}:{asked[:40]}"
    reserve = openrouter_minor(maker.dollars)
    last_look = bool(ctx.extra.get("last_look"))
    try:
        with booking.held():  # nobody takes the place or the money in between
            booked = picture_questions.booked_minor(client, run_id)
            if _orders_so_far(client, run_id, key) >= MOST:
                _logger.info("made.no_more", shot=order.shot, most=MOST)
                return None
            if booked + reserve > picture_questions._limit(last_look):
                _logger.warning("made.money_used_up", shot=order.shot)
                return None
            url = f"{cfg.base_url.rstrip('/')}/images"
            call = openrouter._send(client, url, resolve_secret(cfg.secret_env), body, key, reserve)
    except PipelineFailure as exc:
        if exc.failure_type not in (FailureType.UNKNOWN_OUTCOME, FailureType.RETRYABLE):
            raise
        _logger.warning("made.lost", shot=order.shot, error=exc.message)
        return None
    if call.status != 200:
        _logger.warning("made.refused", shot=order.shot, status=call.status)
        return None
    try:
        raw = base64.b64decode(call.json()["data"][0]["b64_json"], validate=True)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        _logger.warning("made.no_picture", shot=order.shot)
        return None
    kind = _kind(raw)
    return (raw, kind) if kind else None


def _kind(raw: bytes) -> str | None:
    """The kind of file, or None for no picture or one too small for a film."""
    import cv2
    import numpy as np

    kind = next((name for start, name in _KINDS if raw.startswith(start)), None)
    if kind is None:
        return None
    try:
        picture = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        return None
    return kind if picture is not None and picture.shape[1] >= _LEAST_WIDTH else None
