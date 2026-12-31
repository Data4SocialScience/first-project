"""Choose the text provider for brief, research, and script stages.

`VP_M1_PROVIDER` selects `ollama`, `gemini`, `openai` (`openapi` is accepted), or `openrouter`.
OpenRouter is never picked by itself, and its model is always named (`text_model` in the profile).
When it is unset, an Ollama key keeps the existing path so other keys on the
same machine are not spent by accident. Gemini, then OpenAI, are used only
when the Ollama key is absent. A failed call is never retried on another
provider.
"""

from __future__ import annotations

import json
import os
import re
from html.parser import HTMLParser
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import (
    GEMINI_MAX_OUTPUT_TOKENS,
    OPENAI_MAX_OUTPUT_TOKENS,
    UnknownPrice,
    gemini_reserve_minor,
    openai_reserve_minor,
)
from vp.providers import openrouter
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderCall, ProviderHTTPClient
from vp.providers.secrets import resolve_secret

PROVIDERS = ("ollama", "gemini", "openai", "openrouter")
_SECRET_ENV = {
    "ollama": "OLLAMA_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}
_CONFIG_NAME = {
    "ollama": "ollama_cloud",
    "gemini": "gemini",
    "openai": "openai",
    "openrouter": "openrouter",
}
_DEFAULT_MODEL = {"gemini": "gemini-3.5-flash-lite", "openai": "gpt-4o"}


def resolve_m1_provider() -> str:
    """Return the text provider for this process. Fails closed on a bad choice."""
    explicit = os.environ.get("VP_M1_PROVIDER", "").strip().lower()
    if explicit in ("openapi", "open_ai"):
        explicit = "openai"
    if explicit:
        if explicit not in PROVIDERS:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "VP_M1_PROVIDER must be ollama, gemini, openai, or openrouter",
                {"value": explicit},
            )
        secret_env = _SECRET_ENV[explicit]
        if not os.environ.get(secret_env, "").strip():
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"{secret_env} is not set for VP_M1_PROVIDER={explicit}",
                {"provider": explicit, "secret_env": secret_env},
            )
        return explicit
    if os.environ.get("OLLAMA_API_KEY", "").strip():
        return "ollama"
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini"
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return "openai"
    return "ollama"


def m1_model(provider: str, requested: str) -> str:
    """Profile model for Ollama; Gemini or OpenAI defaults otherwise."""
    override = os.environ.get("VP_M1_MODEL", "").strip()
    if override:
        return override
    if provider == "ollama":
        return requested
    return _DEFAULT_MODEL.get(provider, requested)


def _credit_reserve(provider: str, model: str, input_chars: int, search_calls: int) -> int:
    """Reserve the worst case. A model with no price entry is not sent."""
    try:
        if provider == "openai":
            return openai_reserve_minor(
                model=model, input_chars=input_chars, search_calls=search_calls
            )
        if provider == "gemini":
            return gemini_reserve_minor(
                model=model, input_chars=input_chars, search_calls=search_calls
            )
    except UnknownPrice as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            str(exc),
            {"provider": provider, "model": model},
        ) from exc
    raise PipelineFailure(
        FailureType.POLICY_BLOCKED,
        f"chat provider {provider!r} is not gemini or openai",
        {"provider": provider},
    )


def describe_m1_provider() -> str:
    provider = resolve_m1_provider()
    requested = "gemma4:31b" if provider == "ollama" else ""
    return f"{provider} ({m1_model(provider, requested)})"


def text_client(ctx: Any, provider: str) -> tuple[ProviderHTTPClient, str, str]:
    """HTTP client whose allowlist is the selected provider, not a shared one."""
    cfg = get_provider_config(_CONFIG_NAME[provider])
    key = resolve_secret(cfg.secret_env or _SECRET_ENV[provider])
    extra = getattr(ctx, "extra", {}) or {}
    stage_ctx = getattr(ctx, "stage_ctx", None)
    run_id = extra.get("run_id") or getattr(stage_ctx, "run_id", None) or ctx.job_id
    if provider == "ollama":
        base_url = os.environ.get("VP_OLLAMA_API_BASE", cfg.base_url).rstrip("/")
    else:
        base_url = cfg.base_url.rstrip("/")
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        transport=extra.get("http_transport"),
    )
    return client, base_url, key


def apply_search_tool(body: dict[str, Any], *, provider: str, allow_search: bool) -> dict[str, Any]:
    """Attach a provider search tool only when the caller asked for one.

    Evidence review for marketing passes allow_search=False, so the tool is
    not attached. Chat calls leave it off unless a caller opts in.
    """
    if not allow_search:
        body.pop("tools", None)
        return body
    if provider == "gemini":
        body["tools"] = [{"google_search": {}}]
    elif provider == "openai":
        body["tools"] = [{"type": "web_search"}]
    return body


def chat_completion(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    system: str,
    user: str,
    model: str,
    idempotency_key: str,
    *,
    provider: str,
    json_mode: bool,
    allow_search: bool = False,
) -> tuple[str, ProviderCall]:
    """One chat call. The key is a header, never a URL query."""
    model = m1_model(provider, model)
    if provider == "gemini":
        generation: dict[str, Any] = {
            "temperature": 0.2,
            "maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS,
        }
        if json_mode:
            generation["responseMimeType"] = "application/json"
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": generation,
        }
        if system.strip():
            body["systemInstruction"] = {"parts": [{"text": system}]}
        apply_search_tool(body, provider=provider, allow_search=allow_search)
        url = f"{base_url}/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        estimated = _credit_reserve(provider, model, len(system) + len(user), 0)
    elif provider == "openai":
        body = {
            "model": model,
            "max_tokens": OPENAI_MAX_OUTPUT_TOKENS,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        apply_search_tool(body, provider=provider, allow_search=allow_search)
        url = f"{base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        estimated = _credit_reserve(provider, model, len(system) + len(user), 0)
    elif provider == "openrouter":
        return openrouter_chat(
            client, base_url, key, system, user, model, idempotency_key, json_mode=json_mode
        )
    else:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"chat provider {provider!r} is not gemini, openai or openrouter",
            {"provider": provider},
        )
    call = client.request(
        "POST",
        url,
        json_body=body,
        headers=headers,
        idempotency_key=f"{idempotency_key}:{provider}",
        estimated_minor=estimated,
    )
    _raise_for_status(provider, call, model)
    text = gemini_text(call.json()) if provider == "gemini" else openai_chat_text(call.json())
    return text, call


def openrouter_chat(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    system: str,
    user: str,
    model: str,
    idempotency_key: str,
    *,
    json_mode: bool,
) -> tuple[str, ProviderCall]:
    """One call to exactly this model. `VP_M1_MODEL` does not change it."""
    call = openrouter.chat(
        client, base_url, key, system, user, model, idempotency_key, json_mode=json_mode
    )
    _raise_for_status("openrouter", call, model)
    return openai_chat_text(openrouter.checked_answer(call, model)), call


def web_search(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    *,
    provider: str,
    model: str,
    topic: str,
    queries: list[str],
    language: str,
    region: str,
    idempotency_key: str,
) -> tuple[str, list[dict[str, str]], ProviderCall, str]:
    """Provider search tool. Cited pages are read afterwards, and only when they are public https."""
    model = m1_model(provider, model)
    query_lines = "\n".join(f"- {q}" for q in queries)
    prompt = (
        "Search the web and report the facts you find. Include a publication date "
        "only when the page itself states one.\n"
        f"Topic: {topic}\nLanguage: {language}\nRegion: {region}\nQueries:\n{query_lines}"
    )
    searches = max(1, len(queries))
    body: dict[str, Any]
    if provider == "gemini":
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS},
            "tools": [{"google_search": {}}],
        }
        url = f"{base_url}/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        estimated = _credit_reserve(provider, model, len(prompt), searches)
    elif provider == "openai":
        body = {
            "model": model,
            "max_output_tokens": OPENAI_MAX_OUTPUT_TOKENS,
            "instructions": "Cite only pages the search tool returned.",
            "input": prompt,
            "tools": [{"type": "web_search"}],
            "include": ["web_search_call.action.sources"],
        }
        url = f"{base_url}/responses"
        headers = {"Authorization": f"Bearer {key}"}
        estimated = _credit_reserve(provider, model, len(prompt), searches)
    elif provider == "openrouter":
        call = openrouter.search(client, base_url, key, prompt, model, searches, idempotency_key)
        _raise_for_status(provider, call, model)
        text, sources = parse_openai_citations(openrouter.checked_answer(call, model))
        return text, sources, call, model
    else:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"search provider {provider!r} is not gemini, openai or openrouter",
            {"provider": provider},
        )
    call = client.request(
        "POST",
        url,
        json_body=body,
        headers=headers,
        idempotency_key=f"{idempotency_key}:{provider}",
        estimated_minor=estimated,
    )
    _raise_for_status(provider, call, model)
    payload = call.json()
    if provider == "gemini":
        text, sources = parse_gemini_grounding(payload)
    else:
        text, sources = parse_openai_citations(payload)
    return text, sources, call, model


def skipped_queries(payload: Any, queries: list[str], found: bool) -> list[str]:
    """The questions the model did not search for. It is asked to search once for each, in order,
    but on 31 December 2026 it seems to have searched once for three."""
    output = payload.get("output") if isinstance(payload, dict) else None
    done = sum(
        isinstance(item, dict) and item.get("type") in ("openrouter:web_search", "web_search_call")
        for item in output or []
    )
    if not done and found:
        return []  # this provider does not say how often it searched
    return queries[done:]


def _searched(payload: Any) -> list[tuple[str, list[str]]]:
    """Each search that was made, with the pages it found, where the provider says so."""
    output = payload.get("output") if isinstance(payload, dict) else None
    made = []
    for item in output or []:
        if not isinstance(item, dict) or item.get("type") not in (
            "openrouter:web_search",
            "web_search_call",
        ):
            continue
        action = item.get("action")
        action = action if isinstance(action, dict) else {}
        urls = [str(s.get("url") or "") for s in action.get("sources") or [] if isinstance(s, dict)]
        made.append((" ".join(str(action.get("query") or "").split()).casefold(), urls))
    return made


def left_out(payload: Any, queries: list[str], found: bool) -> list[str]:
    """Like `skipped_queries`, but by the words, because a model does not keep to the order."""
    made = _searched(payload)
    words = {query for query, _ in made if query}
    if len(made) >= len(queries) or not words:
        return skipped_queries(payload, queries, found)
    missing = [q for q in queries if " ".join(q.split()).casefold() not in words]
    # A model may type a search a little differently: never more than the number that is missing.
    return missing[: len(queries) - len(made)]


def from_every_search(payload: Any, hits: list[dict[str, str]]) -> list[dict[str, str]]:
    """The best page of each search first, then the second of each. Otherwise the reading is over
    before it comes to the last searches; in test video 3 those had the best pages."""
    ranks: dict[str, int] = {}
    for _, urls in _searched(payload):
        for rank, url in enumerate(urls):
            ranks[url] = min(rank, ranks.get(url, rank))
    return sorted(hits, key=lambda hit: ranks.get(hit["url"], len(hits)))


def gemini_text(payload: dict[str, Any]) -> str:
    parts: list[str] = []
    for candidate in payload.get("candidates") or []:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            if isinstance(part, dict) and part.get("text"):
                parts.append(str(part["text"]))
    return "\n".join(parts)


def openai_chat_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or "")


def parse_gemini_grounding(payload: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    """Sources are grounding chunks. Dates are left empty on purpose."""
    text = gemini_text(payload)
    metadata: dict[str, Any] = {}
    for candidate in payload.get("candidates") or []:
        if isinstance(candidate, dict) and isinstance(candidate.get("groundingMetadata"), dict):
            metadata = candidate["groundingMetadata"]
            break
    chunks = metadata.get("groundingChunks") or []
    excerpts = [""] * len(chunks)
    for support in metadata.get("groundingSupports") or []:
        if not isinstance(support, dict):
            continue
        segment = support.get("segment") or {}
        segment_text = str(segment.get("text") or "").strip()
        for index in support.get("groundingChunkIndices") or []:
            if isinstance(index, int) and 0 <= index < len(excerpts) and segment_text:
                excerpts[index] = f"{excerpts[index]} {segment_text}".strip()
    sources: list[dict[str, str]] = []
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            continue
        web = chunk.get("web") or chunk.get("retrievedContext") or {}
        if not isinstance(web, dict):
            continue
        url = str(web.get("uri") or web.get("url") or "")
        if not url.startswith("https://"):
            continue
        title = str(web.get("title") or "Web source")
        sources.append(
            {
                "url": url,
                "title": title,
                "excerpt": excerpts[index] or title,
                "publication_date": "",
            }
        )
    return text, sources


def parse_openai_citations(payload: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    """Keep url_citation targets and search-tool sources. The model does not get to invent URLs."""
    texts: list[str] = []
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        texts.append(output_text)
    sources: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            text = str(part.get("text") or "")
            if text and text not in texts:
                texts.append(text)
            for ann in part.get("annotations") or []:
                if not isinstance(ann, dict) or ann.get("type") != "url_citation":
                    continue
                url = str(ann.get("url") or "")
                if not url.startswith("https://") or url in seen:
                    continue
                seen.add(url)
                start = ann.get("start_index")
                end = ann.get("end_index")
                excerpt = ""
                if (
                    isinstance(start, int)
                    and isinstance(end, int)
                    and 0 <= start < end <= len(text)
                ):
                    excerpt = text[start:end].strip()
                title = str(ann.get("title") or "Web source")
                sources.append(
                    {
                        "url": url,
                        "title": title,
                        "excerpt": excerpt or title,
                        "publication_date": "",
                    }
                )
        action = item.get("action") if item.get("type") == "web_search_call" else None
        if not isinstance(action, dict):
            continue
        for source in action.get("sources") or []:
            if not isinstance(source, dict):
                continue
            url = str(source.get("url") or "")
            if not url.startswith("https://") or url in seen:
                continue
            seen.add(url)
            title = str(source.get("title") or "Web source")
            sources.append(
                {
                    "url": url,
                    "title": title,
                    "excerpt": title,
                    "publication_date": "",
                }
            )
    return "\n".join(texts), sources


_PAGE_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "canvas",
        "template",
        "nav",
        "footer",
        "header",
        "aside",
    }
)
_PAGE_REGION_TOKENS = frozenset(
    {
        "cookie",
        "cookies",
        "consent",
        "nav",
        "navbar",
        "menu",
        "footer",
        "sidebar",
        "share",
        "social",
        "breadcrumb",
    }
)
_PAGE_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "article", "section", "blockquote"}
)
_PAGE_DATE_PROPS = frozenset(
    {
        "article:published_time",
        "og:published_time",
        "datepublished",
        "pubdate",
        "publishdate",
        "sailthru.date",
        "parsely-pub-date",
        "date",
    }
)
_PAGE_TEXT_CAP = 12000
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


def _region_tokens(attrs: dict[str, str]) -> bool:
    role = attrs.get("role", "").lower()
    if role in {"navigation", "banner", "contentinfo", "complementary"}:
        return True
    blob = f"{attrs.get('id', '')} {attrs.get('class', '')}".lower()
    tokens = set(re.split(r"[^a-z0-9]+", blob))
    return bool(tokens & _PAGE_REGION_TOKENS)


class _PageTextParser(HTMLParser):
    """Keep article text and stated publication dates. Drop scripts and navigation."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.description = ""
        self.published: list[str] = []
        self._article: list[str] = []
        self._body: list[str] = []
        self._stack: list[tuple[str, str]] = []
        self._json: list[str] = []
        self._in_title = False

    def _skipping(self) -> bool:
        return any(kind == "skip" for kind, _tag in self._stack)

    def _in_article(self) -> bool:
        return any(kind == "article" for kind, _tag in self._stack) and not self._skipping()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr = {key.lower(): (value or "") for key, value in attrs}
        kind = "ok"
        if tag == "script" and "ld+json" in attr.get("type", ""):
            kind = "json"
        elif tag in _PAGE_SKIP_TAGS or _region_tokens(attr):
            kind = "skip"
        elif tag == "article":
            kind = "article"
        if tag == "meta":
            self._take_meta(attr)
        if tag == "time":
            raw = attr.get("datetime", "").strip()
            if raw:
                self.published.append(raw)
        if tag in _VOID_TAGS:
            if tag in _PAGE_BLOCK_TAGS and not self._skipping():
                self._push("\n")
            return
        self._stack.append((kind, tag))
        if tag == "title" and not self._skipping():
            self._in_title = True
        if tag in _PAGE_BLOCK_TAGS and not self._skipping():
            self._push("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        index = next(
            (i for i in range(len(self._stack) - 1, -1, -1) if self._stack[i][1] == tag),
            None,
        )
        if index is None:
            if tag == "title":
                self._in_title = False
            return
        closing = self._stack[index:]
        del self._stack[index:]
        if any(kind == "json" for kind, _closed in closing):
            self._take_json("".join(self._json))
            self._json = []
        if tag == "title":
            self._in_title = False
        if tag in _PAGE_BLOCK_TAGS and not self._skipping():
            self._push("\n")

    def handle_data(self, data: str) -> None:
        if self._stack and self._stack[-1][0] == "json":
            self._json.append(data)
            return
        if self._skipping() or not data.strip():
            return
        if self._in_title:
            self.title_parts.append(data.strip())
        self._push(data)

    def _push(self, text: str) -> None:
        self._body.append(text)
        if self._in_article():
            self._article.append(text)

    def _take_meta(self, attr: dict[str, str]) -> None:
        prop = (attr.get("property") or attr.get("name") or attr.get("itemprop") or "").lower()
        content = attr.get("content", "").strip()
        if not content:
            return
        if (
            prop in {"description", "og:description", "twitter:description"}
            and not self.description
        ):
            self.description = content
        if prop in _PAGE_DATE_PROPS:
            self.published.append(content)

    def _take_json(self, raw: str) -> None:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return
        found: list[str] = []

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                value = node.get("datePublished")
                if isinstance(value, str) and value.strip():
                    found.append(value.strip())
                for child in node.values():
                    walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)

        walk(payload)
        self.published.extend(found)

    def article_text(self) -> str:
        title = re.sub(r"\s+", " ", " ".join(self.title_parts)).strip()
        article = _collapse_page_text(self._article)
        body = _collapse_page_text(self._body)
        main = article if len(article) >= 400 else body
        parts = [part for part in (title, self.description.strip(), main) if part]
        text = "\n".join(parts).strip()
        if len(text) > _PAGE_TEXT_CAP:
            text = text[:_PAGE_TEXT_CAP]
        return text


def _collapse_page_text(parts: list[str]) -> str:
    lines: list[str] = []
    for line in "".join(parts).splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned and (not lines or lines[-1] != cleaned):
            lines.append(cleaned)
    return "\n".join(lines)


def page_text_and_date(body: bytes, content_type: str) -> tuple[str, list[str]]:
    """Visible article text, and date strings the page itself states."""
    charset = "utf-8"
    match = re.search(r"charset=\s*\"?([A-Za-z0-9._-]+)", content_type or "", re.IGNORECASE)
    if match:
        charset = match.group(1)
    try:
        html = body.decode(charset, errors="replace")
    except LookupError:
        html = body.decode("utf-8", errors="replace")
    parser = _PageTextParser()
    parser.feed(html)
    parser.close()
    return parser.article_text(), parser.published


def _raise_for_status(provider: str, call: ProviderCall, model: str) -> None:
    detail = {"provider": provider, "status": call.status, "model": model}
    if call.status == 429:
        raise PipelineFailure(
            FailureType.RATE_LIMITED,
            f"{provider} rate limit (HTTP 429)",
            detail,
        )
    if call.status >= 500:
        raise PipelineFailure(
            FailureType.RETRYABLE,
            f"{provider} returned HTTP {call.status}",
            detail,
        )
    if call.status >= 400:
        raise PipelineFailure(
            FailureType.FATAL,
            f"{provider} client error HTTP {call.status}",
            detail,
        )
