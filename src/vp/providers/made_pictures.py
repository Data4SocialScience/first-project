"""Still pictures made by a cheap picture model through OpenRouter, booked before they are sent.

The price is fixed for each picture, whatever its size. Each order is one booked call. Its answer
is saved like every paid answer, so a video that stopped and goes on gets the same picture again
without paying. It belongs to its shot and the spoken words: after a stop the search may end a
little differently, and then the same picture is ordered in other words. An order whose answer was
lost is never sent again; once, a new one takes its place. Prices and the limits
for a video stand in `vp.ledger.made_pictures`.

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

from sqlalchemy import select

from vp.adapters.builtins.text_adapters import LIC_MIT
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.contracts.base import Capability
from vp.contracts.capabilities import StockCandidate
from vp.db.models import LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger import booking
from vp.ledger.made_pictures import KEY, opening_model, orders_left, reserve_minor
from vp.observability import get_logger
from vp.providers import openrouter
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret
from vp.visuals.made import Order

ADAPTER = "openrouter_pictures"  # its name in the profile
PROVIDER = "made"  # the name of the source in the finished film
LICENCE = "AI-made picture"
AT_ONCE = 4
_REFUSED = 2  # so many new orders in a row without a picture, and the others are not sent
_LEAST_WIDTH = 1000
_KINDS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG", "image/png"), (b"RIFF", "image/webp"))

_logger = get_logger("vp.providers.made_pictures")


@dataclass(frozen=True)
class Maker:
    provider: str  # the only one that may answer
    size: dict[str, str] = field(default_factory=dict)


# No model whose maker does not offer it in our region: OpenRouter's terms (5.7) forbid it.
MAKERS = {
    "recraft/recraft-v4.1-flash-v2": Maker("recraft"),
    "black-forest-labs/flux-3-image-klein": Maker(
        "black-forest-labs", {"resolution": "2K", "output_format": "jpeg"}
    ),
    "google/gemini-nano-banana-3": Maker("google-vertex", {"resolution": "1K"}),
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
    voice_chars: int = 0,
) -> dict[str, StockCandidate]:
    """The pictures that could be made. What is missing was refused, lost or over the limit.

    The openings come from a better model, `opening_model`. What it does not make, `model` makes.
    """
    maker_of(model)
    if not orders:
        return {}
    better = opening_model(model, aspect_ratio)
    maker_of(better)
    openings = [
        order
        for order in orders
        if order.opening
        and better != model
        and not _is_paid(ctx, _key(ctx, order, attempt, model, aspect_ratio))
    ]
    ways: dict[str, Any] = {"aspect_ratio": aspect_ratio, "voice_chars": voice_chars}
    # An order on its way holds more than it costs. Near the limit, two at once would refuse one.
    first = _ordered(ctx, openings, attempt, better, at_once=AT_ONCE if attempt == 1 else 1, **ways)
    others = [order for order in orders if order.shot not in first]
    data = first | _ordered(ctx, others, attempt, model, at_once=AT_ONCE, **ways)
    found: dict[str, StockCandidate] = {}
    for order in orders:
        if got := data.get(order.shot):
            picture, kind = got
            scene = scenes[order.shot]
            by = better if order.shot in first else model
            params = {"model": by, "scene_id": order.shot, "order": order.prompt}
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
                # The edit finds a picture by the planned query of its shot; the order is in `params`.
                query=str(scene.get("visual_query") or order.text),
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


def _ordered(
    ctx: Any,
    orders: Sequence[Order],
    attempt: int,
    model: str,
    *,
    aspect_ratio: str,
    voice_chars: int,
    at_once: int,
) -> dict[str, tuple[bytes, str]]:
    """The pictures that this one model made, by shot."""
    if not orders:
        return {}
    lost: set[str] = set()  # a server error or no answer

    def one(order: Order, again: bool = False) -> tuple[bytes, str] | None:
        return _picture(
            ctx, order, attempt, model=model, aspect_ratio=aspect_ratio, voice_chars=voice_chars,
            lost=lost, again=again,
        )  # fmt: skip

    # What is paid comes first and always: no limit and no refusal of a new one keeps it away.
    paid = [o for o in orders if _is_paid(ctx, _key(ctx, o, attempt, model, aspect_ratio))]
    data: dict[str, tuple[bytes, str] | None] = {order.shot: one(order) for order in paid}
    new = [order for order in orders if order.shot not in data]
    for order in new[:_REFUSED]:  # a refusal is not repeated for all
        data[order.shot] = one(order)
        if data[order.shot] is not None:
            break
    others = [order for order in new if order.shot not in data]
    if others and any(data.get(order.shot) for order in new):
        with ThreadPoolExecutor(min(at_once, len(others))) as pool:
            waiting = {o.shot: pool.submit(copy_context().run, one, o) for o in others}
            data |= {shot: job.result() for shot, job in waiting.items()}
    for order in orders:
        if order.shot in lost and data.get(order.shot) is None:
            data[order.shot] = one(order, again=True)
            if data[order.shot] is None:
                break  # the server is still not well
    return {shot: picture for shot, picture in data.items() if picture is not None}


def _key(
    ctx: Any, order: Order, attempt: int, model: str, aspect_ratio: str, again: bool = False
) -> str:
    """The name of an order in the record. How it is worded is no part of it."""
    after_the_voice = bool(ctx.extra.get("last_look"))
    video = ctx.extra.get("run_id") or ctx.job_id
    named = [video, model, aspect_ratio, order.shot, order.words, attempt, after_the_voice]
    named += ["in place of a lost one"] if again else []
    return f"{KEY}:{sha256_hex(repr(named).encode())[:40]}"


def _client(ctx: Any) -> ProviderHTTPClient:
    return ProviderHTTPClient(
        allowed_hosts=get_provider_config(openrouter.PROVIDER).allowed_hosts,
        redirect_policy="deny",
        run_id=ctx.extra.get("run_id") or ctx.job_id,
        transport=ctx.extra.get("http_transport"),
    )


@booking.one_at_a_time
def _is_paid(ctx: Any, key: str) -> bool:
    """Only the money record of this video knows it."""
    ledger = _client(ctx)._get_ledger()
    if ledger is None:
        return False
    paid = select(LedgerEntry.id).where(
        LedgerEntry.job_id == (ctx.extra.get("run_id") or ctx.job_id),
        LedgerEntry.idempotency_key.like(f"{key}%"),
        LedgerEntry.state == "SETTLED",
    )
    return ledger.session.scalars(paid).first() is not None


def _picture(
    ctx: Any,
    order: Order,
    attempt: int,
    *,
    model: str,
    aspect_ratio: str,
    voice_chars: int = 0,
    lost: set[str] | None = None,
    again: bool = False,
) -> tuple[bytes, str] | None:
    maker = MAKERS[model]
    run_id = ctx.extra.get("run_id") or ctx.job_id
    cfg = get_provider_config(openrouter.PROVIDER)
    client = _client(ctx)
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
    key = _key(ctx, order, attempt, model, aspect_ratio, again)
    try:
        with booking.held():  # nobody takes the place or the money in between
            left = orders_left(
                client,
                run_id,
                model,
                key=key,
                before_voice_chars=voice_chars,
                last_look=bool(ctx.extra.get("last_look")),
            )
            if left < 1:
                _logger.info("made.no_more", shot=order.shot)
                return None
            url = f"{cfg.base_url.rstrip('/')}/images"
            call = openrouter._send(
                client, url, resolve_secret(cfg.secret_env), body, key, reserve_minor(model)
            )
    except PipelineFailure as exc:
        if exc.failure_type not in (FailureType.UNKNOWN_OUTCOME, FailureType.RETRYABLE):
            raise
        _logger.warning("made.lost", shot=order.shot, error=exc.message)
        if lost is not None:
            lost.add(order.shot)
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
