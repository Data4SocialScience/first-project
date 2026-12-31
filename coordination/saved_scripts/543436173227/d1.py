from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
p=Path("src/vp/source_gate.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw
s=raw.replace("_ascii_digits","ascii_digits"); p.write_bytes(s.encode("utf-8"))
edit("src/vp/source_gate.py",
('''def without_phone_numbers(text: str) -> str:
    def drop(match: re.Match[str]) -> str:
        return " " if 9 <= sum(ch.isdigit() for ch in match.group()) <= 15 else match.group()

    return _PHONE.sub(drop, ascii_digits(text))
''','''def _phone_digits(written: str) -> str:
    """The digits without a leading 0, or nothing when this is not a phone number."""
    digits = re.sub(r"\\D", "", written)
    return digits.lstrip("0") if 9 <= len(digits) <= 15 else ""


def without_phone_numbers(text: str, *, only: str | None = None) -> str:
    """Take phone numbers out. With ``only``, just the ones that text names, +92 or 0 alike."""
    named = [_phone_digits(m.group()) for m in _PHONE.finditer(ascii_digits(only or ""))]

    def drop(match: re.Match[str]) -> str:
        digits = _phone_digits(match.group())
        known = only is None or any(n and (digits.endswith(n) or n.endswith(digits)) for n in named)
        return " " if digits and known else match.group()

    return _PHONE.sub(drop, ascii_digits(text))
'''),
('''    ``closing``: the closing line may hold a phone number and the client's own call to action.
''','''    ``closing``: the closing line may hold a phone number and the client's own call to action.
    In any other line only the phone number and address of that call to action may stand.
'''),
('''    spoken = without_phone_numbers(sentence) if closing else sentence
''','''    spoken = without_phone_numbers(sentence, only=None if closing else call_to_action)
'''))
edit("src/vp/providers/ollama.py",
('''    nums = set(re.findall(r"\\d+(?:\\.\\d+)?%?", text))
    urls = {m.lower() for m in re.findall(r"[a-z0-9.-]+\\.[a-z]{2,}(?:/\\S*)?", text, re.I)}
''','''    text = ascii_digits(text)
    nums = set(re.findall(r"\\d+(?:\\.\\d+)?%?", text))
    # A full stop after an address ends the sentence; it is not part of the address.
    urls = {
        m.lower().removeprefix("www.").rstrip(".,;:!?)\\"'\\u060c\\u061f\\u06d4")
        for m in re.findall(r"[a-z0-9.-]+\\.[a-z]{2,}(?:/\\S*)?", text, re.I)
    }
'''),
('''    spoken = without_phone_numbers(statement) if closing else statement
''','''    spoken = without_phone_numbers(statement, only=None if closing else call_to_action)
'''))
p=Path("src/vp/providers/ollama.py"); raw=p.read_bytes().decode("utf-8")
a="    UNCHECKED,\n" if "\r\n" not in raw else "    UNCHECKED,\r\n"
assert raw.count(a)==1; p.write_bytes(raw.replace(a,a+a.replace("UNCHECKED","ascii_digits")).encode("utf-8"))
edit("src/vp/adapters/supplied_narration.py",
('''        art = ctx.write_artifact(
            json.dumps({"segments": segments}, ensure_ascii=False).encode(),
''','''        # The text itself is checked like any other. Only what the client typed as the call to
        # action in the brief shows which address and phone number are theirs.
        brief = json.loads(ctx.read_bytes(request.brief_ref.artifact_id)) if request.brief_ref else {}
        call_to_action = str(brief.get("cta") or "")
        art = ctx.write_artifact(
            json.dumps(
                {"segments": segments, "call_to_action": call_to_action}, ensure_ascii=False
            ).encode(),
'''))
