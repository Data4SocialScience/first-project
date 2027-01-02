"""The new script stage as three pipeline adapters. They run only when the switch is on.

``script_stage_plan``: from the client's request to research questions (one model call).
``script_stage_gaps``: reads the pages of the first search and says what to search for next.
``script_stage``: from saved pages to a checked script (two companies).
``script_stage_evidence``: no model. It compares the saved verdicts with the saved pages.

``vp.providers`` registers these adapters, so provider code is imported where it is used.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from typing import Any, get_args

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.contracts.base import Capability
from vp.contracts.capabilities import ClaimMapEntry, ClaimStatus
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.scripting.check import refusal
from vp.scripting.models import FactCard, Page, Plan, ScriptBrief, SpeakingStyle
from vp.scripting.output import script_payload
from vp.scripting.pictures import with_picture_notes
from vp.scripting.research import Notes, look_for_gaps
from vp.scripting.stage import understand, write_script
from vp.source_gate import quote_is_in_source

SWITCH = "VP_SCRIPT_STAGE"
PLAN, SCRIPT, EVIDENCE = "script_stage_plan", "script_stage", "script_stage_evidence"
GAPS = "script_stage_gaps"
# A longer script does not fit in one reply of 8,192 tokens.
MAX_SECONDS = 300.0
# Models that already have a price in vp.ledger.estimate. Code confirms every quote the
# reader brings, so the reader may be a cheaper one.
_MODELS = {
    "openai": {"read": "gpt-4o-mini", "write": "gpt-4o"},
    "gemini": {"read": "gemini-3.5-flash-lite", "write": "gemini-3.5-flash-lite"},
}
_OTHER = {"openai": "gemini", "gemini": "openai"}
# Through OpenRouter one key serves both companies. The profile's text_model writes.
OPENROUTER_READER = "openai/gpt-6-luna"
OPENROUTER_CHECKER = "anthropic/claude-haiku-5.5"
# Who tells the script: the owner's choice between two texts, 2 January 2027 ("I prefer T1 script").
# Change only this line. Empty: text_model writes everything, as before.
# A name from the price list in estimate.py, such as google/gemini-4-carbon or openai/gpt-6.2-sol:
# that one tells the whole text, and STORY_REPAIRS plans, cuts, repairs and polishes it. Neither is
# ever a model of the checker's company. VP_STORYTELLER sets it for one run.
STORYTELLER = "google/gemini-4-carbon"
# Counts only with a storyteller. Not text_model: that one also drives the shot list, the editor and
# the title, and a dear one there would hold money back until the very end of a video.
STORY_REPAIRS = "openai/gpt-6.2-sol"
_PRESENTER = {"footage": "video", "photo": "photo"}


def new_stage_is_on() -> bool:
    """Off unless the operator sets the switch. A client's brief cannot turn it on."""
    value = os.environ.get(SWITCH, "").strip().lower()
    if value in ("", "old"):
        return False
    if value == "new":
        return True
    raise PipelineFailure(
        FailureType.POLICY_BLOCKED, f"{SWITCH} must be 'old' or 'new'", {"value": value}
    )


def storyteller() -> str:
    """The model that tells, or nothing. Only OpenRouter reaches every company with one key."""
    if os.environ.get("VP_M1_PROVIDER", "").strip().lower() != "openrouter":
        return ""
    return os.environ.get("VP_STORYTELLER", STORYTELLER).strip()


def refuse_another_way(steps: set[str]) -> None:
    """A stopped job goes on in the way of writing it began with. `steps` are its earlier steps.

    The two ways share no saved result, so the other one would write and pay the script again.
    """
    # Only the new way plans its questions before the research.
    began = "new" if "script_plan" in steps else "old" if steps & {"research", "script"} else ""
    now = "new" if new_stage_is_on() else "old"
    if began and began != now:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"This job began in the {began} way of writing, and {SWITCH} now says {now}. It would "
            f"write and pay its whole script again. Set {SWITCH}={began} and resume it.",
            {"began": began, "now": now},
        )


class CountedModel:
    """One company's model. Every call goes through the approval file and the spend record."""

    def __init__(self, ctx: AdapterRunContext, company: str, model: str) -> None:
        """`company` is a provider. Behind OpenRouter the company is the maker in the model."""
        self._provider = company
        self.company = model.split("/", 1)[0] if company == "openrouter" else company
        self.model = model
        from vp.providers.m1_backend import text_client

        self._client, self._base_url, self._key = text_client(ctx, company)

    def ask(self, step: str, system: str, user: str) -> str:
        """One call, and one more when the reply is not JSON. Never a third."""
        digest = sha256_hex(f"{self.model}\n{system}\n{user}".encode())[:24]
        text = self._send(system, user, f"script_stage:{step}:{digest}")
        if _is_json_object(text):
            return text
        again = f"{user}\n\nYour previous reply was not one JSON object. Answer with JSON only."
        return self._send(system, again, f"script_stage:{step}:{digest}:again")

    def _send(self, system: str, user: str, key: str) -> str:
        from vp.providers.m1_backend import chat_completion, openrouter_chat

        if self._provider == "openrouter":
            text, _ = openrouter_chat(
                self._client,
                self._base_url,
                self._key,
                system,
                user,
                self.model,
                key,
                json_mode=True,
            )
            return text
        text, _ = chat_completion(
            self._client,
            self._base_url,
            self._key,
            system,
            user,
            self.model,
            key,
            provider=self._provider,
            json_mode=True,
        )
        return text


def _is_json_object(text: str) -> bool:
    cleaned = text.strip().strip("`").removeprefix("json").strip()
    try:
        return isinstance(json.loads(cleaned), dict)
    except json.JSONDecodeError:
        return False


def _models(ctx: AdapterRunContext) -> dict[str, CountedModel]:
    """Both companies, before the first paid call, so a missing key costs nothing."""
    from vp.providers.m1_backend import resolve_m1_provider

    named = os.environ.get("VP_M1_MODEL", "").strip()
    if os.environ.get("VP_M1_PROVIDER", "").strip().lower() == "openrouter":
        route = resolve_m1_provider()
        if named.split("/", 1)[0] in ("", OPENROUTER_CHECKER.split("/", 1)[0]):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "VP_M1_MODEL (text_model in the profile) must name a writing model from another "
                "company than the checker",
                {"writer": named, "checker": OPENROUTER_CHECKER},
            )
        teller = storyteller()
        if teller:
            from vp.ledger.estimate import openrouter_rate

            for model in (teller, STORY_REPAIRS):
                if model.split("/", 1)[0] == OPENROUTER_CHECKER.split("/", 1)[0]:
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED,
                        "The storyteller must come from another company than the checker",
                        {"storyteller": model, "checker": OPENROUTER_CHECKER},
                    )
                openrouter_rate(model)  # one without a price stops here, before anything is paid
        return ({"teller": CountedModel(ctx, route, teller)} if teller else {}) | {
            "reader": CountedModel(ctx, route, OPENROUTER_READER),
            "writer": CountedModel(ctx, route, STORY_REPAIRS if teller else named),
            "checker": CountedModel(ctx, route, OPENROUTER_CHECKER),
        }
    if named:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "VP_M1_MODEL names one model for every company. Unset it for the new script stage.",
            {},
        )
    writer = resolve_m1_provider()
    if writer not in _MODELS:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "The new script stage needs VP_M1_PROVIDER=openrouter, or openai or gemini and both keys",
            {"provider": writer},
        )
    checker = _OTHER[writer]
    return {
        "reader": CountedModel(ctx, writer, _MODELS[writer]["read"]),
        "writer": CountedModel(ctx, writer, _MODELS[writer]["write"]),
        "checker": CountedModel(ctx, checker, _MODELS[checker]["write"]),
    }


def _script_brief(ctx: AdapterRunContext, request: Any, brief_id: str) -> ScriptBrief:
    data = json.loads(ctx.read_bytes(brief_id).decode("utf-8"))
    style = str(data.get("script_style") or "")
    if style not in ("news", "explainer", "marketing"):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "Choose what kind of video this is: news, explainer or marketing",
            {"script_style": style},
        )
    speaking = str(data.get("speaking_style") or "teacher")
    if speaking not in get_args(SpeakingStyle):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            f"Choose how the voice speaks: {' or '.join(get_args(SpeakingStyle))}",
            {"speaking_style": speaking},
        )
    seconds = float(data.get("target_duration_s") or 0)
    if not 0 < seconds <= MAX_SECONDS:
        raise PipelineFailure(
            FailureType.USER_INPUT,
            f"The new script stage writes videos of up to {MAX_SECONDS / 60:.0f} minutes",
            {"target_duration_s": seconds},
        )
    region = str(data.get("audience_region") or "").strip()
    facts = data.get("offer_facts") or () if style == "marketing" else ()
    return ScriptBrief.model_validate(
        {
            "request": str(request.params["request"]),
            "style": style,
            "language": str(data.get("language") or ""),
            "target_seconds": seconds,
            "chars_per_second": float(request.params["chars_per_second"]),
            "audience": f"viewers in {region}" if region else "",
            "client_facts": [str(fact) for fact in facts],
            "call_to_action": str(data.get("cta") or "").strip(),
            "presenter": _PRESENTER.get(str(data.get("presenter") or ""), "none"),
            "time_sensitive": bool(request.params.get("time_sensitive")),
            "speaking_style": speaking,
        }
    )


def _saved_text(ctx: AdapterRunContext, source: Mapping[str, Any]) -> str:
    ref = source.get("excerpt_ref")
    if isinstance(ref, Mapping) and ref.get("artifact_id"):
        return ctx.read_bytes(str(ref["artifact_id"])).decode("utf-8", errors="replace")
    return str(source.get("content") or source.get("excerpt") or "")


def _saved_sources(ctx: AdapterRunContext, research_id: str) -> list[dict[str, Any]]:
    data = json.loads(ctx.read_bytes(research_id).decode("utf-8"))
    return [
        {**source, "content": _saved_text(ctx, source)}
        for source in data.get("sources") or []
        if isinstance(source, dict) and source.get("identifier")
    ]


class _Adapter:
    adapter_id = ""
    version = "1.0.0"
    capability: Capability
    companies: tuple[str, ...] = ("openai", "gemini", "openrouter")

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    @classmethod
    def manifest(cls) -> AdapterManifest:
        from vp.providers.config import get_provider_config

        hosts = [h for name in cls.companies for h in get_provider_config(name).allowed_hosts]
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=not cls.companies,
            nondeterminism_notes="Paid text models; every reply is kept" if cls.companies else "",
            languages=("ur", "en"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
            network=NetworkPolicy(allowed_hosts=tuple(hosts), redirect_policy="same_host"),
        )

    def _save(self, ctx: AdapterRunContext, payload: Mapping[str, Any]) -> dict[str, Any]:
        return ctx.write_artifact(
            json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )


class ScriptStagePlan(_Adapter):
    adapter_id = PLAN
    capability = Capability.BRIEF_NORMALIZATION

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        brief = _script_brief(ctx, request, request.raw_brief_ref.artifact_id)
        plan = understand(brief, _models(ctx)["writer"])
        art = self._save(ctx, plan.model_dump(mode="json"))
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


def _pages(ctx: AdapterRunContext, research_id: str) -> list[Page]:
    return [
        Page(
            identifier=str(source["identifier"]),
            url=str(source.get("url") or ""),
            title=str(source.get("title") or ""),
            text=source["content"],
            publication_date=source.get("publication_date"),
        )
        for source in _saved_sources(ctx, research_id)
        # The client's own facts come from the brief, as cards of their own kind.
        if source.get("url") and source["content"] and source.get("status") == "verified"
    ]


class ScriptStageGaps(_Adapter):
    adapter_id = GAPS
    capability = Capability.BRIEF_NORMALIZATION

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        brief = _script_brief(ctx, request, request.raw_brief_ref.artifact_id)
        plan = Plan.model_validate_json(ctx.read_bytes(request.params["plan_artifact_id"]))
        pages = _pages(ctx, str(request.params["research_artifact_id"]))
        models = _models(ctx)
        notes = look_for_gaps(brief, plan, pages, models["reader"], models["writer"])
        art = self._save(ctx, notes.model_dump(mode="json"))
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class ScriptStage(_Adapter):
    adapter_id = SCRIPT
    capability = Capability.SCRIPT_WRITING

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        brief = _script_brief(ctx, request, request.brief_ref.artifact_id)
        plan = Plan.model_validate_json(ctx.read_bytes(request.params["plan_artifact_id"]))
        pages = _pages(ctx, request.research_ref.artifact_id)
        saved = request.params.get("notes_artifact_id")
        notes = Notes.model_validate_json(ctx.read_bytes(str(saved))) if saved else None
        models = _models(ctx)
        script = write_script(brief, plan, pages, **models, notes=notes)
        script = with_picture_notes(script, brief.request, models["reader"])
        payload = script_payload(script, brief)
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[self._save(ctx, payload)],
            extra={"segments": payload["segments"], "warnings": payload["warnings"]},
        )


class ScriptStageEvidence(_Adapter):
    """The last look before approval 1, without a model.

    A sentence is refused when it has no verdict for its exact words, when a quote is not on
    the saved page, or when the code checks of the stage no longer hold.
    """

    adapter_id = EVIDENCE
    capability = Capability.EVIDENCE_REVIEW
    companies = ()

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        script = json.loads(ctx.read_bytes(request.claims_ref.artifact_id).decode("utf-8"))
        sources = {
            str(source["identifier"]): source
            for source in _saved_sources(ctx, request.sources_ref.artifact_id)
        }
        cards = {c["card_id"]: FactCard.model_validate(c) for c in script.get("cards") or []}
        verdicts = {v["item_id"]: v for v in script.get("verdicts") or []}
        items: list[tuple[str, str, str | None]] = [
            (item_id, str(script.get(key) or ""), None)
            for item_id, key in (("title", "title"), ("screen", "opening_text"))
            if script.get(key)
        ]
        for segment in script.get("segments") or []:
            lines = segment.get("sentences") or []
            if " ".join(line["text"] for line in lines) != segment["text"]:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "The spoken text of the script differs from its checked sentences",
                    {"segment_id": segment.get("segment_id")},
                )
            items += [(x["sentence_id"], x["text"], segment["segment_id"]) for x in lines]
        entries = [
            self._entry(verdicts.get(item_id), item_id, text, segment_id, cards, sources, script)
            for item_id, text, segment_id in items
        ]
        risks = [f"{e.statement}: {e.note}" for e in entries if e.status == ClaimStatus.UNSUPPORTED]
        art = self._save(
            ctx,
            {
                "claim_map": [e.model_dump(mode="json") for e in entries],
                "unresolved_risks": risks,
                "model_id": "no_model_call",
            },
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"claim_map": entries, "unresolved_risks": risks},
        )

    @staticmethod
    def _entry(
        verdict: Mapping[str, Any] | None,
        item_id: str,
        text: str,
        segment_id: str | None,
        cards: Mapping[str, FactCard],
        sources: Mapping[str, dict[str, Any]],
        script: Mapping[str, Any],
    ) -> ClaimMapEntry:
        cited = [cards[name] for name in (verdict or {}).get("cards") or () if name in cards]
        if verdict is None or verdict["text"] != text:
            problem: str | None = "These exact words were never checked"
        else:
            problem = refusal(
                {**verdict, "verdict": verdict["status"]},
                text,
                cards,
                str(script.get("call_to_action") or ""),
            )
        for card in cited:
            page = sources.get(card.source_id)
            if page is None or not quote_is_in_source(card.quote, [page]):
                problem = problem or "The quote is not on the saved page"
        supported = verdict is not None and verdict["status"] == "supported"
        page = sources.get(cited[0].source_id) if cited else None
        status = ClaimStatus.SUPPORTED if supported else ClaimStatus.OPINION
        return ClaimMapEntry(
            claim_id=item_id,
            status=ClaimStatus.UNSUPPORTED if problem else status,
            source_ids=tuple(dict.fromkeys(card.source_id for card in cited)),
            statement=text,
            sentence=text,
            segment_id=segment_id,
            source=page.get("title") if page else None,
            source_url=page.get("url") if page else None,
            publication_date=(page.get("publication_date") if page else None) or "unknown",
            retrieval_date=page.get("retrieved_at") if page else None,
            quote=cited[0].quote if cited else None,
            note=problem or "",
        )


SCRIPT_STAGE_ADAPTERS: dict[str, type[_Adapter]] = {
    PLAN: ScriptStagePlan,
    GAPS: ScriptStageGaps,
    SCRIPT: ScriptStage,
    EVIDENCE: ScriptStageEvidence,
}

__all__ = [
    "EVIDENCE",
    "GAPS",
    "PLAN",
    "SCRIPT",
    "SCRIPT_STAGE_ADAPTERS",
    "new_stage_is_on",
    "storyteller",
]
