from pathlib import Path
p=Path("src/vp/source_gate.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:80]); s=s.replace(a,b)
sub('QUESTION_NOTE = "Question; not checked as a factual claim"\n','')
sub('''def _plain(text: str) -> str:
    """Lower-case words only, so spacing, quote marks and vowel signs do not matter."""
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = "".join(ch for ch in folded if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join(re.findall(r"\\w+", folded))


def numbers_in(text: str) -> set[str]:
    """Numbers as plain ASCII, so Urdu digits and 1,200 match their source."""
    ascii_text = "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text or ""
    )
    ascii_text''','''# Nobody could check an amount after one of these if it hid behind a phone number.
_AMOUNT_WORD = r"(?:%|percent|per\\s+cent|rupees?\\b|rs\\b|pkr|dollars?|usd|off\\b|فیصد|روپے|ڈالر)"
# 0300 1234567, +92 300 1234567 and 111-222-333. Nine to fifteen digits, never a price.
_PHONE = re.compile(
    rf"(?<![\\w.,])(?:[+0][\\d ()-]{{7,18}}\\d|\\d{{3,4}}(?:-\\d{{3,4}}){{2}})(?!\\d|\\s*{_AMOUNT_WORD})",
    re.IGNORECASE,
)
_LINK = re.compile(r"(?:[a-z0-9-]+\\.)+[a-z]{2,}(?:/[^\\s,;!?\\u061f\\u06d4]*)?")
# What a client can be held to, whatever the topic. English and Urdu forms share a name, so an
# Urdu script can be compared with English facts. Code knows a promise only by these words;
# any other promise is left to the model.
_PROMISES = {
    "guarantee": r"\\bguarant|\\bwarrant(?:y|ies|ed)\\b|گارنٹی|ضمانت",
    "promise": r"\\bpromis(?:e|es|ed)\\b|وعدہ",
    "approval": r"\\b(?:approved|certified|endorsed|accredited)\\b|منظور شدہ|تصدیق شدہ|سند یافتہ",
    "proof": r"\\bproven\\b|ثابت شدہ",
    "free": r"(?<!feel )(?<!-)\\bfree\\b(?!-| (?:up|your|yourself)\\b)"
    r"|\\b(?:no|without) (?:cost|charge|paying)\\b|مفت|بلا معاوضہ",
    "discount": r"%|\\bpercent\\b|\\bper cent\\b|\\bdiscount|\\bhalf[ -]price\\b|فیصد|رعایت|ڈسکاؤنٹ|آدھی قیمت",
    "refund": r"\\brefund|\\bmoney[ -]back\\b|پیسے واپس|رقم واپس",
    "no risk": r"\\brisk[ -]free\\b|\\b(?:no|without) risk\\b|بغیر کسی خطرے",
}


def _folded(text: str) -> str:
    """One form for capitals, spacing and vowel signs."""
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = "".join(ch for ch in folded if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join(folded.split())


def _plain(text: str) -> str:
    """Lower-case words only, so spacing, quote marks and vowel signs do not matter."""
    return " ".join(re.findall(r"\\w+", _folded(text)))


def _ascii_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text or "")


def without_phone_numbers(text: str) -> str:
    def drop(match: re.Match[str]) -> str:
        return " " if 9 <= sum(ch.isdigit() for ch in match.group()) <= 15 else match.group()

    return _PHONE.sub(drop, _ascii_digits(text))


def links_in(text: str) -> set[str]:
    """Web and mail addresses without www, also when written as "name dot com"."""
    spelled = re.sub(r"\\s+dot\\s+(?=[a-z])", ".", _folded(text))
    return {m.removeprefix("www.").rstrip("./") for m in _LINK.findall(spelled)}


def unknown_links(sentence: str, known_texts: list[str]) -> set[str]:
    """Addresses nobody saved. A bare host matches a saved page on that host."""
    known: set[str] = set()
    for text in known_texts:
        known |= links_in(text)
    return {
        link
        for link in links_in(sentence)
        if link not in known and not any(seen.startswith(f"{link}/") for seen in known)
    }


def promises_in(text: str) -> set[str]:
    folded = _folded(text)
    return {name for name, pattern in _PROMISES.items() if re.search(pattern, folded)}


def numbers_in(text: str) -> set[str]:
    """Numbers as plain ASCII, so Urdu digits and 1,200 match their source."""
    ascii_text = _ascii_digits(text)
    ascii_text''')
i=s.index("def question_without_fact("); j=s.index("def _saved_texts(",i); s=s[:i]+s[j:]
sub('''    sources: list[Mapping[str, Any]],
    numbers_exempt: bool = False,
) -> str | None:
    """Why code refuses a verdict the model gave, or None. Code never improves a verdict."""
''','''    sources: list[Mapping[str, Any]],
    closing: bool = False,
    call_to_action: str = "",
    client_offer: bool = False,
) -> str | None:
    """Why code refuses a verdict the model gave, or None. Code never improves a verdict.

    ``closing``: the closing line may hold a phone number and the client's own call to action.
    ``client_offer``: the sources are facts the client gave, so a promise must be among them.
    """
''')
i=s.index('''        extra = unsourced_numbers(sentence, cited)
    elif status == "opinion"'''); j=s.index("def review_script_claims(",i)
s=s[:i]+'''    elif status != "opinion":
        return None
    own_words = call_to_action if closing else ""
    spoken = without_phone_numbers(sentence) if closing else sentence
    proof = cited if status == "supported" else sources
    extra = unsourced_numbers(spoken, proof) - numbers_in(own_words)
    if extra:
        return f"Number not in the source: {', '.join(sorted(extra))}"
    known = [_source_text(source) for source in sources]
    addresses = [str(source.get("url") or "") for source in sources]
    unknown = unknown_links(sentence, [*known, *addresses, call_to_action])
    if unknown:
        return f"Address not in the sources: {', '.join(sorted(unknown))}"
    if closing or client_offer:
        invented = promises_in(sentence) - promises_in(" \\n ".join([*known, own_words]))
        if invented:
            return f"Offer or promise the client did not give: {', '.join(sorted(invented))}"
    return None


'''+s[j:]
sub('''    ``opinion``: a question that names no claim id and holds no number.
    ``unchecked``: everything else. The claim id is known, but nobody has yet compared
    the sentence with the source. This function never returns ``supported``.
''','''    ``unchecked``: everything else, questions included. Nobody has yet compared the
    sentence with the source. This function never returns ``supported``.
''')
sub('''            if question_without_fact(text, cites=bool(claim_id)):
                status, note = "opinion", QUESTION_NOTE
            elif claim is not None:''','''            if claim is not None:''')
sub('''            elif forgotten or _is_question(text):''','''            elif forgotten or (_is_question(text) and not claim_id):''')
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))

p=Path("src/vp/providers/ollama.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
sub("    QUESTION_NOTE,\n",""); sub("    question_without_fact,\n","")
sub('''    claim: dict[str, Any], sources_by_id: dict[str, dict[str, Any]]
) -> str:
    """Free first look''','''    claim: dict[str, Any],
    sources_by_id: dict[str, dict[str, Any]],
    *,
    closing: bool = False,
    call_to_action: str = "",
) -> str:
    """Free first look''')
sub('''    links = {t for t in _inventable_tokens(statement) if re.search(r"[a-z]", t)}
    if numbers_in(statement) - numbers_in(cited) or links - _inventable_tokens(cited):
''','''    spoken = without_phone_numbers(statement) if closing else statement
    own_words = call_to_action if closing else ""
    extra = numbers_in(spoken) - numbers_in(cited) - numbers_in(own_words)
    if extra or unknown_links(statement, [cited, call_to_action]):
''')
sub('''            for c in claims_to_check:
                own_sources = c.get("source_ids") if c.get("sentence") else None
                spoken = str(c.get("sentence") or c.get("statement") or "")
                if question_without_fact(spoken, cites=bool(own_sources)):
                    decided[c["claim_id"]] = (ClaimStatus.OPINION, QUESTION_NOTE)
                elif offer_facts_only:
                    if classify_offer_fact_claim(c, known_sources_by_id) == "unsupported":
''','''            for c in claims_to_check:
                spoken = str(c.get("sentence") or c.get("statement") or "")
                if offer_facts_only:
                    first_look = classify_offer_fact_claim(
                        c,
                        known_sources_by_id,
                        closing=str(c.get("segment_id")) in cta_segments,
                        call_to_action=call_to_action,
                    )
                    if first_look == "unsupported":
''')
sub('''                elif not allow_search:
                    decided[''','''                elif not allow_search and not (_looks_like_question(spoken) and not c.get("source_ids")):
                    decided[''')
cta='''        cta_segments = {
            str(seg.get("segment_id"))
            for seg in claims_data.get("segments") or []
            if isinstance(seg, dict) and seg.get("kind") == "cta"
        }
'''
sub(cta,'')
sub('''        # Free checks first. They may refuse a sentence or set a plain question aside.
        # They never call a sentence supported; only a comparison with the source can.
''',cta+'''        # The client's own words, saved by the script stage from the brief.
        call_to_action = str(claims_data.get("call_to_action") or "").strip()

        # Free checks first. They may refuse a sentence, but never call one supported;
        # only a comparison with the source can.
''')
sub('''                numbers_exempt=str(orig_c.get("segment_id")) in cta_segments,
''','''                closing=str(orig_c.get("segment_id")) in cta_segments,
                call_to_action=call_to_action,
                client_offer=offer_facts_only,
''')
sub('''            "Verified Sources:\\n" + "\\n".join(sources_summary) + "\\n\\n"
            "Factual Claims:\\n"''','''            "Verified Sources:\\n" + "\\n".join(sources_summary) + "\\n\\n"
            + (
                "The client asked for this call to action. A sentence that only repeats it is an "
                f"opinion: {call_to_action}\\n\\n"
                if call_to_action
                else ""
            )
            + "Factual Claims:\\n"''')
sub('schema_version = "1.2"','schema_version = "1.3"')
sub('''            "source_claims": source_claims,
            "length_shortened"''','''            "source_claims": source_claims,
            "call_to_action": cta_text,
            "length_shortened"''')
i=s.index("from vp.source_gate import ("); j=s.index(")",i); block=s[i:j]
names=sorted({n.strip() for n in block.split("(")[1].replace("\n","").split(",") if n.strip()}|{"without_phone_numbers","unknown_links"},key=lambda n:(not n.isupper(),n))
s=s[:i]+"from vp.source_gate import (\n"+"".join(f"    {n},\n" for n in names)+s[j:]
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
