from pathlib import Path
p=Path("src/vp/source_gate.py"); s=p.read_text(encoding="utf-8")

s=s.replace('''count as one source. A confirmed date is the page or search-hit date. A date
taken only from the URL is not confirmed.
"""''','''count as one source. A confirmed date is the page or search-hit date. A date
taken only from the URL is not confirmed.

The second half checks the finished script. Code here can only refuse a sentence
or hand it to the evidence reviewer. A claim id is where the writer says a fact
came from; it is never proof that the source says it.
"""''')
s=s.replace("import re\nfrom collections.abc","import re\nimport unicodedata\nfrom collections.abc")

a=s.index("def review_script_claims(")
s=s[:a]+'''UNCHECKED = "unchecked"
_MIN_QUOTE_WORDS = 3
_SENTENCE_END = re.compile(r"(?<=[.!?\\u061f\\u06d4])\\s+|\\n+")
_NUMBER = re.compile(r"\\d+(?:\\.\\d+)?")


def _plain(text: str) -> str:
    """Lower-case words only, so spacing, quote marks and vowel signs do not matter."""
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = "".join(ch for ch in folded if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join(re.findall(r"\\w+", folded))


def numbers_in(text: str) -> set[str]:
    """Numbers as plain ASCII, so Urdu digits and 1,200 match their source."""
    ascii_text = "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text or ""
    )
    ascii_text = ascii_text.replace("\\u066b", ".")
    ascii_text = re.sub(r"(?<=\\d)[,\\u066c](?=\\d{2,3}(?!\\d))", "", ascii_text)
    found: set[str] = set()
    for raw in _NUMBER.findall(ascii_text):
        whole, _, fraction = raw.partition(".")
        fraction = fraction.rstrip("0")
        found.add((whole.lstrip("0") or "0") + (f".{fraction}" if fraction else ""))
    return found


def spoken_pieces(segment: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every sentence the viewer will hear, with the writer's own entry when there is one.

    The spoken text decides. A sentence missing from the writer's ``sentences`` list
    is added with ``listed`` False, and an entry that is no longer spoken is left out.
    """
    text = str(segment.get("text") or "").strip()
    raw = segment.get("sentences")
    entries: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list | tuple) else ():
        if not isinstance(item, Mapping):
            continue
        entry_text = str(item.get("sentence") or item.get("text") or "").strip()
        if entry_text:
            entries.append({**item, "text": entry_text, "listed": True})
    if not text:
        return entries
    spoken = f" {_plain(text)} "
    kept = [item for item in entries if f" {_plain(item['text'])} " in spoken]
    known = [f" {_plain(item['text'])} " for item in kept]
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        plain = _plain(sentence)
        if plain and not any(f" {plain} " in entry for entry in known):
            kept.append({"text": sentence, "listed": False})
    return kept


def _source_text(source: Mapping[str, Any]) -> str:
    return " ".join(
        str(part)
        for part in (source.get("title"), body_text(source), source.get("publication_date"))
        if part
    )


def unsourced_numbers(sentence: str, sources: list[Mapping[str, Any]]) -> set[str]:
    allowed: set[str] = set()
    for source in sources:
        allowed |= numbers_in(_source_text(source))
    return numbers_in(sentence) - allowed


def quote_is_in_source(quote: str, sources: list[Mapping[str, Any]]) -> bool:
    """The quote is one unbroken passage of a cited source, not a single common word."""
    plain = _plain(quote)
    if not plain:
        return False
    long_enough = len(plain.split()) >= _MIN_QUOTE_WORDS
    for source in sources:
        body = _plain(body_text(source))
        if plain == body or (long_enough and f" {plain} " in f" {body} "):
            return True
    return False


def overrule_verdict(
    *,
    sentence: str,
    status: str,
    quote: str,
    cited: list[Mapping[str, Any]],
    sources: list[Mapping[str, Any]],
    numbers_exempt: bool = False,
) -> str | None:
    """Why code refuses a verdict the model gave, or None. Code never improves a verdict."""
    if status not in ("supported", "opinion", "conflicting", "unsupported"):
        return f"The review returned {status!r}, which is not a verdict"
    if status == "supported":
        if not cited:
            return "No saved source is cited for this sentence"
        if not quote_is_in_source(quote, cited):
            return "The quote given as proof is not in the cited source"
        extra = unsourced_numbers(sentence, cited)
    elif status == "opinion" and not numbers_exempt:
        extra = unsourced_numbers(sentence, sources)
    else:
        extra = set()
    if extra:
        return f"Number not in the source: {', '.join(sorted(extra))}"
    return None


def review_script_claims(
    script: Mapping[str, Any], sources: list[Any]
) -> list[dict[str, Any]] | None:
    """Sort the spoken sentences before the evidence reviewer reads them.

    ``unsupported``: the writer named no claim id, or one that does not exist.
    ``opinion``: a question that names no claim id and holds no number.
    ``unchecked``: everything else. The claim id is known, but nobody has yet compared
    the sentence with the source. This function never returns ``supported``.
    None means the script carries no claim ids at all.
    """
    raw_claims = script.get("source_claims")
    if not isinstance(raw_claims, list) or not raw_claims:
        return None
    known = {
        str(item.get("claim_id")): item
        for item in raw_claims
        if isinstance(item, dict) and item.get("claim_id")
    }
    if not known:
        return None
    segments = script.get("segments")
    if not isinstance(segments, list) or not segments:
        return None
    rows: list[dict[str, Any]] = []
    saw_claim_id = False
    for segment in segments:
        if not isinstance(segment, Mapping):
            continue
        segment_claim = str(segment.get("claim_id") or "")
        for piece in spoken_pieces(segment):
            text = piece["text"]
            claim_id = str(piece.get("claim_id") or segment_claim)
            if claim_id:
                saw_claim_id = True
            claim = known.get(claim_id)
            if _is_question(text) and not claim_id and not numbers_in(text):
                status, note = "opinion", "Question; not checked as a factual claim"
            elif claim is not None:
                status, note = UNCHECKED, "Not yet compared with the source"
            elif not claim_id and (_is_question(text) or (segment.get("sentences") and not piece["listed"])):
                status, note = UNCHECKED, "The writer named no source for this sentence"
            else:
                status, note = "unsupported", "Sentence has no claim id from the saved sources"
            rows.append(
                {
                    "claim_id": f"c{len(rows) + 1}",
                    "status": status,
                    "statement": text,
                    "source_ids": [str(item) for item in ((claim or {}).get("source_ids") or [])],
                    "note": note,
                    "quote": None,
                    "segment_id": str(segment.get("segment_id") or "") or None,
                    "sentence": text,
                }
            )
    if not saw_claim_id:
        return None
    return rows
'''
p.write_text(s,encoding="utf-8",newline="\n")
