import sys
from pathlib import Path
if sys.argv[1]=="tests":
    p=Path("tests/test_scripting_stage.py"); s=p.read_text(encoding="utf-8")
    a="def test_marketing_without_a_client_fact_asks_for_one() -> None:"; assert s.count(a)==1
    s=s.replace(a,'''def test_an_invented_offer_or_address_is_refused_when_the_checker_sees_no_fact() -> None:
    card = FactCard(
        card_id="k1", kind="client", source_id="client", fact="It is free.", quote="It is free."
    )
    items = {
        "a": "Results guaranteed, order today.",
        "b": "Visit fake-shop.com today.",
        "c": "Try it free at example.com today.",
        "d": "Start planning today.",
    }
    rows = [{"id": i, "verdict": "no_fact", "cards": []} for i in items]
    checker = Recorded("beta", check={"items": rows})
    refused = check_items(items, [card], checker, call_to_action="Order at example.com/noor")
    assert [r.item_id for r in refused] == ["a", "b"]


'''+a)
else:
    p=Path("src/vp/scripting/check.py"); s=p.read_text(encoding="utf-8")
    def sub(a,b):
        global s
        assert s.count(a)==1,(s.count(a),a[:70]); s=s.replace(a,b)
    sub("import numbers_in\n","import numbers_in, promises_in, unknown_links\n")
    sub("def _refusal(row: Mapping[str, Any], text: str, by_id: Mapping[str, FactCard]) -> str | None:",'''def _refusal(
    row: Mapping[str, Any], text: str, by_id: Mapping[str, FactCard], call_to_action: str
) -> str | None:''')
    sub('''    known: set[str] = set()
    for card in allowed:''','''    known = numbers_in(call_to_action) if verdict == "no_fact" else set()
    for card in allowed:''')
    sub('''        return f"Number not in the quote: {', '.join(sorted(extra))}"
    return None
''','''        return f"Number not in the quote: {', '.join(sorted(extra))}"
    quotes = [card.quote for card in by_id.values()]
    unknown = unknown_links(text, [*quotes, call_to_action])
    if unknown:
        return f"Address not in the sources: {', '.join(sorted(unknown))}"
    client = [card.quote for card in by_id.values() if card.kind == "client"]
    if client or call_to_action:
        invented = promises_in(text) - promises_in(" \\n ".join([*client, call_to_action]))
        if invented:
            return f"Offer or promise the client did not give: {', '.join(sorted(invented))}"
    return None
''')
    sub("    allowed_numbers = numbers_in(call_to_action)\n","")
    i=s.index("            reason = _refusal(row, text, by_id)\n"); j=s.index("        if reason:\n",i)
    s=s[:i]+"            reason = _refusal(row, text, by_id, call_to_action)\n"+s[j:]
p.write_text(s,encoding="utf-8",newline="\n")
