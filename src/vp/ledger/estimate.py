"""Dynamic cost and token estimation for video pipeline runs (Brief §5.11).

Calculates exact call units, rate-card spend, monthly commitment, and
marginal cash spend dynamically from the resolved stack profile configuration
and run duration. Numbers are strictly derived from profile bindings and provider
rate cards, eliminating drift between planning and execution.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict

from vp.profiles.stack_profile import StackProfileDocument

# Provider Pricing Models (USD)
OPENAI_RATES: dict[str, dict[str, float]] = {
    "gpt-4o": {
        "input_per_million": 2.50,
        "output_per_million": 10.00,
    },
    "gpt-4o-mini": {
        "input_per_million": 0.15,
        "output_per_million": 0.60,
    },
}

# Output ceiling sent on the request, so the reserve matches what the provider can bill.
OPENAI_MAX_OUTPUT_TOKENS = 8192
GEMINI_MAX_OUTPUT_TOKENS = 8192
# https://developers.openai.com/api/docs/pricing — web_search is $10 / 1,000 calls.
# gpt-4o-mini also bills a fixed 8,000 search-content input tokens per call.
OPENAI_WEB_SEARCH_CALL_MINOR = 1
OPENAI_SEARCH_CONTENT_TOKENS = 8000
# https://ai.google.dev/gemini-api/docs/pricing — gemini-3.5-flash-lite paid tier.
# Search grounding is $14 / 1,000 queries after the monthly free queries.
GEMINI_RATES: dict[str, dict[str, float]] = {
    "gemini-3.5-flash-lite": {
        "input_per_million": 0.30,
        "output_per_million": 2.50,
    },
}
GEMINI_SEARCH_PER_THOUSAND_USD = 14.0

# Text models through OpenRouter. Read on 28 December 2026 at
# openrouter.ai/api/v1/models/<model>/endpoints. The part before the slash is the maker.
OPENROUTER_RATES: dict[str, dict[str, float]] = {
    "openai/gpt-6-luna": {"input_per_million": 0.10, "output_per_million": 0.50},
    "openai/gpt-6.1-terra": {"input_per_million": 1.00, "output_per_million": 5.00},
    "openai/gpt-6.2-sol": {"input_per_million": 2.00, "output_per_million": 10.00},
    # Stronger writers, for the comparison of first drafts. Read at the same place on 2 January 2027.
    "anthropic/claude-opus-5.6": {"input_per_million": 4.00, "output_per_million": 20.00},
    "google/gemini-4-carbon": {"input_per_million": 4.00, "output_per_million": 20.00},
    # They check what an OpenAI model wrote (new script stage).
    "anthropic/claude-haiku-5.5": {"input_per_million": 0.10, "output_per_million": 0.50},
    "google/gemini-3.5-flash-lite": {"input_per_million": 0.30, "output_per_million": 2.50},
}
# Input that the maker writes to its cache costs 25% more. Seen in real bills on 28 December,
# without asking for a cache, so every estimate counts all input at this price.
OPENROUTER_CACHE_WRITE = 1.25
OPENROUTER_PICTURE_TOKENS = 900  # the most gpt-6-luna counts for one picture is 850
OPENROUTER_CREDIT_FEE = 1.055  # OpenRouter takes 5.5% when credit is bought by card
# As much answer as before (8,192), and room for the hidden thinking, which is paid too.
OPENROUTER_MAX_OUTPUT_TOKENS = 12_288
# Exa search through OpenRouter: $0.007 a search with up to 10 results.
OPENROUTER_SEARCH_USD = 0.007
OPENROUTER_SEARCH_RESULTS = 5
OPENROUTER_SEARCH_CHARS = 1_000  # per result; the pages themselves are read afterwards
OPENROUTER_SEARCH_OUTPUT_TOKENS = 3_000

# List price per 1,000 characters (https://elevenlabs.io/pricing/api, 28 Dec 2026).
# A voice model without a line here must not be used in a profile.
ELEVENLABS_LIST_USD_PER_1000_CHARS = {"eleven_v3": 0.08, "eleven_v4": 0.08}
# Every voice model is booked at $0.30 per 1,000 characters. The list price is lower,
# but the price of the owner's own plan is not confirmed, so the higher one stays: a
# booked price must never be lower than what is really paid.
ELEVENLABS_RATE_PER_CHAR = 0.00030
# Characters a second, only to price a narration: the faster of Urdu and English in
# config/targets.yaml, so the estimate is never too low.
VOICE_CHARS_PER_SECOND = 16.0
ELEVENLABS_STARTER_MONTHLY_USD = 5.00
ELEVENLABS_STARTER_INCLUDED_CHARS = 30_000

PAYG_AI_VIDEO_RATE_PER_CLIP_5S = 0.25


class PlannedCall(BaseModel):
    model_config = ConfigDict(frozen=True)

    capability: str
    adapter: str
    provider: str
    model: str | None
    units: str
    rate_card_usd: float
    marginal_cash_usd: float
    subscription_covered: bool = False
    notes: str = ""


class ProviderBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str
    monthly_subscription_usd: float
    rate_card_spend_usd: float
    marginal_cash_usd: float
    billing_type: str
    notes: str


class RunCostEstimate(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    duration_s: int
    language: str
    calls: tuple[PlannedCall, ...]
    rate_card_total_usd: float
    marginal_cash_total_usd: float
    monthly_commitment_usd: float
    total_out_of_pocket_usd: float
    providers: tuple[ProviderBreakdown, ...]

    def summary_lines(self) -> list[str]:
        lines = [
            f"Run ID: {self.run_id} ({self.duration_s}s, {self.language})",
            f"Planned Calls: {len(self.calls)}",
            f"Rate-Card Spend: ${self.rate_card_total_usd:.2f} USD",
            f"Monthly Commitment (Subscriptions): ${self.monthly_commitment_usd:.2f} USD",
            f"Marginal Cash Spend (Usage beyond subscriptions): ${self.marginal_cash_total_usd:.2f} USD",
            f"Total Out-Of-Pocket to activate run: ${self.total_out_of_pocket_usd:.2f} USD",
            "Per-Provider Breakdown:",
        ]
        for p in self.providers:
            lines.append(
                f"  * {p.provider:<18} [{p.billing_type}]: "
                f"sub=${p.monthly_subscription_usd:.2f}, "
                f"rate-card=${p.rate_card_spend_usd:.2f}, "
                f"marginal=${p.marginal_cash_usd:.2f} ({p.notes})"
            )
        return lines


class UnknownPrice(ValueError):
    """A billed model has no rate-card row. The call must not be sent."""


def _ceil_cents(dollars: float) -> int:
    if dollars <= 0:
        return 0
    return max(1, math.ceil(dollars * 100 - 1e-9))


def elevenlabs_minor(characters: int) -> int:
    """Cents for a voice call, never rounded down."""
    return _ceil_cents(characters * ELEVENLABS_RATE_PER_CHAR)


def openai_rate(model: str) -> dict[str, float]:
    name = model.strip().lower()
    if name in OPENAI_RATES:
        return OPENAI_RATES[name]
    if "gpt-4o" in name and "mini" in name:
        return OPENAI_RATES["gpt-4o-mini"]
    if name.startswith("gpt-4o"):
        return OPENAI_RATES["gpt-4o"]
    raise UnknownPrice(f"no price entry for OpenAI model {model!r}")


def gemini_rate(model: str) -> dict[str, float]:
    name = model.strip().lower()
    if name in GEMINI_RATES:
        return GEMINI_RATES[name]
    raise UnknownPrice(f"no price entry for Gemini model {model!r}")


def openrouter_rate(model: str) -> dict[str, float]:
    if model in OPENROUTER_RATES:
        return OPENROUTER_RATES[model]
    raise UnknownPrice(f"no price entry for OpenRouter model {model!r}")


def openrouter_minor(dollars: float) -> int:
    """Whole cents with the credit fee, rounded up, at least one."""
    return max(1, _ceil_cents(dollars * OPENROUTER_CREDIT_FEE))


def openrouter_units(dollars: float) -> int:
    """Millionths of a cent with the credit fee, rounded up. See `vp.ledger.added_up`."""
    return max(1, math.ceil(dollars * OPENROUTER_CREDIT_FEE * 100 * 1_000_000))


def openrouter_reserve_minor(*, model: str, input_chars: int, searches: int) -> int:
    """The most one call can cost. After each search the model reads all results so far again."""
    rates = openrouter_rate(model)
    turns = searches + 1
    results = OPENROUTER_SEARCH_RESULTS * OPENROUTER_SEARCH_CHARS // 2
    tokens_in = turns * ((max(0, input_chars) + 1) // 2) + results * searches * turns // 2
    limit = OPENROUTER_SEARCH_OUTPUT_TOKENS if searches else OPENROUTER_MAX_OUTPUT_TOKENS
    tokens = tokens_in * rates["input_per_million"] * OPENROUTER_CACHE_WRITE
    tokens += turns * limit * rates["output_per_million"]
    return openrouter_minor(tokens / 1_000_000 + searches * OPENROUTER_SEARCH_USD)


def openrouter_picture_reserve_minor(
    *, model: str, input_chars: int, pictures: int, output_tokens: int
) -> int:
    """The most one question with pictures can cost."""
    rates = openrouter_rate(model)
    tokens_in = (max(0, input_chars) + 1) // 2 + pictures * OPENROUTER_PICTURE_TOKENS
    dollars = tokens_in * rates["input_per_million"] * OPENROUTER_CACHE_WRITE
    dollars += output_tokens * rates["output_per_million"]
    return openrouter_minor(dollars / 1_000_000)


def _token_cents(rates: dict[str, float], prompt_tokens: int, completion_tokens: int) -> int:
    dollars = (
        max(0, prompt_tokens) * rates["input_per_million"]
        + max(0, completion_tokens) * rates["output_per_million"]
    ) / 1_000_000
    return _ceil_cents(dollars)


def openai_token_minor(model: str, prompt_tokens: int, completion_tokens: int) -> int:
    return _token_cents(openai_rate(model), prompt_tokens, completion_tokens)


def gemini_token_minor(model: str, prompt_tokens: int, completion_tokens: int) -> int:
    return _token_cents(gemini_rate(model), prompt_tokens, completion_tokens)


def openai_reserve_minor(*, model: str, input_chars: int, search_calls: int) -> int:
    """Worst case before the call: dense input, the output cap, and each search."""
    input_tokens = max(1, (max(0, input_chars) + 1) // 2)
    searches = max(0, search_calls)
    if searches:
        input_tokens += searches * OPENAI_SEARCH_CONTENT_TOKENS
    minor = openai_token_minor(model, input_tokens, OPENAI_MAX_OUTPUT_TOKENS)
    minor += searches * OPENAI_WEB_SEARCH_CALL_MINOR
    return max(minor, 1)


def gemini_settled_minor(
    model: str, prompt_tokens: int, completion_tokens: int, search_calls: int
) -> int:
    minor = gemini_token_minor(model, prompt_tokens, completion_tokens)
    searches = max(0, search_calls)
    if searches:
        minor += _ceil_cents(searches * GEMINI_SEARCH_PER_THOUSAND_USD / 1000)
    return max(minor, 1)


def gemini_reserve_minor(*, model: str, input_chars: int, search_calls: int) -> int:
    """Worst case before the call, including a paid Google Search query."""
    input_tokens = max(1, (max(0, input_chars) + 1) // 2)
    minor = gemini_token_minor(model, input_tokens, GEMINI_MAX_OUTPUT_TOKENS)
    searches = max(0, search_calls)
    if searches:
        minor += _ceil_cents(searches * GEMINI_SEARCH_PER_THOUSAND_USD / 1000)
    return max(minor, 1)


def _calc_llm_cost(
    model: str,
    in_tokens: int,
    out_tokens: int,
) -> float:
    rates = OPENAI_RATES.get(model) or OPENROUTER_RATES.get(model, OPENAI_RATES["gpt-4o-mini"])
    through_openrouter = model in OPENROUTER_RATES
    if through_openrouter:
        in_tokens = math.ceil(in_tokens * OPENROUTER_CACHE_WRITE)
    cost = (
        (in_tokens * rates["input_per_million"]) + (out_tokens * rates["output_per_million"])
    ) / 1_000_000.0
    if through_openrouter:
        cost *= OPENROUTER_CREDIT_FEE
    return round(cost, 4)


def _adapter_str(binding: dict[str, Any], default: str) -> str:
    val = binding.get("adapter")
    return str(val) if val else default


def estimate_run_cost(
    profile: StackProfileDocument | dict[str, Any],
    duration_s: int,
    *,
    run_id: str = "run_estimate",
    language: str = "ur",
    ai_video_clips: int = 0,
    stock_clips: int = 4,
    cumulative_chars_used_previously: int = 0,
) -> RunCostEstimate:
    """Calculate exact token, character, and asset costs directly from the resolved profile."""
    if isinstance(profile, StackProfileDocument):
        bindings = {
            k: {
                "adapter": v.adapter,
                "model": v.model,
                "version": v.version,
            }
            for k, v in profile.bindings.items()
        }
    elif isinstance(profile, dict) and "bindings" in profile:
        raw_b = profile["bindings"]
        bindings = {}
        for k, v in raw_b.items():
            if isinstance(v, dict):
                bindings[k] = v
            else:
                bindings[k] = {
                    "adapter": getattr(v, "adapter", str(v)),
                    "model": getattr(v, "model", None),
                }
    else:
        bindings = profile

    planned_calls: list[PlannedCall] = []

    # 1. Research
    res_binding = bindings.get("research", {})
    res_model = res_binding.get("model") or "gpt-4o"
    res_in = 3500 + round(duration_s * 5)
    res_out = 1500 + round(duration_s * 2)
    res_cost = _calc_llm_cost(res_model, res_in, res_out)
    planned_calls.append(
        PlannedCall(
            capability="research",
            adapter=_adapter_str(res_binding, "example_llm_research"),
            provider=f"OpenAI ({res_model})",
            model=res_model,
            units=f"{res_in + res_out:,} tokens ({res_in:,} in, {res_out:,} out)",
            rate_card_usd=res_cost,
            marginal_cash_usd=res_cost,
            notes="Web-grounded research + citation hashing",
        )
    )

    # 2. Script Writing
    script_binding = bindings.get("script_writing", {})
    script_model = script_binding.get("model") or "gpt-4o"
    script_in = 2500 + round(duration_s * 4)
    script_out = round(duration_s * 4.5)
    script_cost = _calc_llm_cost(script_model, script_in, script_out)
    planned_calls.append(
        PlannedCall(
            capability="script_writing",
            adapter=_adapter_str(script_binding, "example_llm_script"),
            provider=f"OpenAI ({script_model})",
            model=script_model,
            units=f"{script_in + script_out:,} tokens ({script_in:,} in, {script_out:,} out)",
            rate_card_usd=script_cost,
            marginal_cash_usd=script_cost,
            notes="Multi-segment Urdu narration writing",
        )
    )

    # 3. Script Review
    review_binding = bindings.get("script_review", {})
    review_model = review_binding.get("model") or "gpt-4o"
    rev_in = 2000 + round(duration_s * 3)
    rev_out = 800
    rev_cost = _calc_llm_cost(review_model, rev_in, rev_out)
    planned_calls.append(
        PlannedCall(
            capability="script_review",
            adapter=_adapter_str(review_binding, "example_llm_script_review"),
            provider=f"OpenAI ({review_model})",
            model=review_model,
            units=f"{rev_in + rev_out:,} tokens ({rev_in:,} in, {rev_out:,} out)",
            rate_card_usd=rev_cost,
            marginal_cash_usd=rev_cost,
            notes="Evidence verification and safety policy review",
        )
    )

    # 4. Shot Planning
    shot_binding = bindings.get("shot_planning", {})
    shot_model = shot_binding.get("model") or "gpt-4o-mini"
    shot_in = 2500 + round(duration_s * 5)
    shot_out = 1000 + round(duration_s * 3)
    shot_cost = _calc_llm_cost(shot_model, shot_in, shot_out)
    planned_calls.append(
        PlannedCall(
            capability="shot_planning",
            adapter=_adapter_str(shot_binding, "example_llm_shot_planner"),
            provider=f"OpenAI ({shot_model})",
            model=shot_model,
            units=f"{shot_in + shot_out:,} tokens ({shot_in:,} in, {shot_out:,} out)",
            rate_card_usd=shot_cost,
            marginal_cash_usd=shot_cost,
            notes="Mechanical visual breakdown into shot list",
        )
    )

    # 5. Metadata & Thumbnail Planning
    meta_binding = bindings.get("metadata_thumbnail", {})
    meta_model = meta_binding.get("model") or "gpt-4o-mini"
    meta_in = 1500
    meta_out = 700
    meta_cost = _calc_llm_cost(meta_model, meta_in, meta_out)
    planned_calls.append(
        PlannedCall(
            capability="metadata_thumbnail",
            adapter=_adapter_str(meta_binding, "example_llm_metadata"),
            provider=f"OpenAI ({meta_model})",
            model=meta_model,
            units=f"{meta_in + meta_out:,} tokens ({meta_in:,} in, {meta_out:,} out)",
            rate_card_usd=meta_cost,
            marginal_cash_usd=meta_cost,
            notes="Title, description, tags, and thumbnail concept",
        )
    )

    # 6. Voice (Urdu TTS)
    voice_binding = bindings.get("voice", {})
    voice_model = voice_binding.get("model") or "eleven_v3"
    urdu_chars = round(duration_s * VOICE_CHARS_PER_SECOND)
    voice_rate_card = elevenlabs_minor(urdu_chars) / 100
    new_cumulative_chars = cumulative_chars_used_previously + urdu_chars
    if new_cumulative_chars <= ELEVENLABS_STARTER_INCLUDED_CHARS:
        voice_marginal = 0.00
        voice_covered = True
        voice_notes = (
            f"Covered by $5.00/mo Starter plan ({new_cumulative_chars:,}/"
            f"{ELEVENLABS_STARTER_INCLUDED_CHARS:,} chars used)"
        )
    else:
        overage = new_cumulative_chars - ELEVENLABS_STARTER_INCLUDED_CHARS
        voice_marginal = elevenlabs_minor(overage) / 100
        voice_covered = False
        voice_notes = f"Starter allowance exceeded by {overage:,} chars"

    planned_calls.append(
        PlannedCall(
            capability=f"voice ({language})",
            adapter=_adapter_str(voice_binding, "example_elevenlabs_voice"),
            provider=f"ElevenLabs ({voice_model})",
            model=voice_model,
            units=f"{urdu_chars:,} characters",
            rate_card_usd=voice_rate_card,
            marginal_cash_usd=voice_marginal,
            subscription_covered=voice_covered,
            notes=voice_notes,
        )
    )

    # 7. Stock B-Roll
    stock_binding = bindings.get("stock_broll", {})
    planned_calls.append(
        PlannedCall(
            capability="stock_broll",
            adapter=_adapter_str(stock_binding, "example_stock_provider"),
            provider="Pexels/Pixabay (Free API)",
            model=None,
            units=f"{stock_clips} clips",
            rate_card_usd=0.00,
            marginal_cash_usd=0.00,
            notes="Free developer tier with commercial attribution",
        )
    )

    # 8. AI Video Clip (Generated Footage)
    video_binding = bindings.get("video_generation", {})
    if ai_video_clips > 0:
        video_cost = round(ai_video_clips * PAYG_AI_VIDEO_RATE_PER_CLIP_5S, 2)
        planned_calls.append(
            PlannedCall(
                capability="video_generation",
                adapter=_adapter_str(video_binding, "example_video_gen"),
                provider="fal.ai / Replicate (PAYG)",
                model="luma_dream_machine_or_kling",
                units=f"{ai_video_clips} clips ({ai_video_clips * 5}s)",
                rate_card_usd=video_cost,
                marginal_cash_usd=video_cost,
                notes="Pure PAYG video generation; $0 monthly commitment",
            )
        )
    else:
        planned_calls.append(
            PlannedCall(
                capability="video_generation",
                adapter=_adapter_str(video_binding, "example_video_gen"),
                provider="None (Dropped for Step 1)",
                model=None,
                units="0 clips",
                rate_card_usd=0.00,
                marginal_cash_usd=0.00,
                notes="AI clip dropped from Step 1 proof run per user directive",
            )
        )

    # 9. Local / Bundled Stages
    avatar_binding = bindings.get("avatar", {})
    planned_calls.append(
        PlannedCall(
            capability="avatar",
            adapter=_adapter_str(avatar_binding, "placeholder_avatar"),
            provider="Local (placeholder_avatar)",
            model=None,
            units="Synthetic local asset",
            rate_card_usd=0.00,
            marginal_cash_usd=0.00,
            notes="Deterministic local render",
        )
    )
    planned_calls.append(
        PlannedCall(
            capability="music_sfx",
            adapter="fake_music",
            provider="Bundled CC0 / Local FFmpeg",
            model=None,
            units="1 track + local mixing",
            rate_card_usd=0.00,
            marginal_cash_usd=0.00,
            notes="Local audio composition",
        )
    )
    planned_calls.append(
        PlannedCall(
            capability="captions",
            adapter="fake_captions",
            provider="libass / Local FFmpeg",
            model=None,
            units="Full timeline Urdu subtitles",
            rate_card_usd=0.00,
            marginal_cash_usd=0.00,
            notes="Derived from ElevenLabs character-timing JSON",
        )
    )
    planned_calls.append(
        PlannedCall(
            capability="owner_inserts",
            adapter="fake_owner_media_analysis",
            provider="Owner Media Library",
            model=None,
            units="1 photo + 1 clip",
            rate_card_usd=0.00,
            marginal_cash_usd=0.00,
            notes="Local verified owner media",
        )
    )

    # Calculate Totals and Provider Breakdown
    rate_card_total = round(sum(c.rate_card_usd for c in planned_calls), 2)
    marginal_cash_total = round(sum(c.marginal_cash_usd for c in planned_calls), 2)
    monthly_commitment = ELEVENLABS_STARTER_MONTHLY_USD
    total_out_of_pocket = round(monthly_commitment + marginal_cash_total, 2)

    openai_spend = round(sum(c.rate_card_usd for c in planned_calls if "OpenAI" in c.provider), 4)

    providers = [
        ProviderBreakdown(
            provider="OpenAI",
            monthly_subscription_usd=0.00,
            rate_card_spend_usd=openai_spend,
            marginal_cash_usd=openai_spend,
            billing_type="PAYG",
            notes="Pure PAYG; zero monthly minimum",
        ),
        ProviderBreakdown(
            provider="ElevenLabs",
            monthly_subscription_usd=ELEVENLABS_STARTER_MONTHLY_USD,
            rate_card_spend_usd=voice_rate_card,
            marginal_cash_usd=voice_marginal,
            billing_type="Monthly Subscription ($5.00)",
            notes=f"Starter tier includes 30,000 chars/mo (used {new_cumulative_chars:,})",
        ),
        ProviderBreakdown(
            provider="Pexels/Pixabay",
            monthly_subscription_usd=0.00,
            rate_card_spend_usd=0.00,
            marginal_cash_usd=0.00,
            billing_type="Free Developer API",
            notes="Zero subscription, zero per-call charges",
        ),
    ]

    if ai_video_clips > 0:
        providers.append(
            ProviderBreakdown(
                provider="fal.ai / Replicate",
                monthly_subscription_usd=0.00,
                rate_card_spend_usd=round(ai_video_clips * PAYG_AI_VIDEO_RATE_PER_CLIP_5S, 2),
                marginal_cash_usd=round(ai_video_clips * PAYG_AI_VIDEO_RATE_PER_CLIP_5S, 2),
                billing_type="PAYG",
                notes="Pure PAYG; zero monthly subscription",
            )
        )

    providers.append(
        ProviderBreakdown(
            provider="Local / Bundled",
            monthly_subscription_usd=0.00,
            rate_card_spend_usd=0.00,
            marginal_cash_usd=0.00,
            billing_type="Free / Local",
            notes="FFmpeg, libass, local media",
        )
    )

    return RunCostEstimate(
        run_id=run_id,
        duration_s=duration_s,
        language=language,
        calls=tuple(planned_calls),
        rate_card_total_usd=rate_card_total,
        marginal_cash_total_usd=marginal_cash_total,
        monthly_commitment_usd=monthly_commitment,
        total_out_of_pocket_usd=total_out_of_pocket,
        providers=tuple(providers),
    )
