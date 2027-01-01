"""The better research: short searches, every good page, a second search for what is missing.

Test video 3 (1 January 2027): searches of forty words found fish farming, the reading stopped
before three reports about scams, and the whole script came from one blog.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import tests.test_script_stage_connected as connected
from tests.m1_helpers import make_ctx
from tests.test_scripting_stage import PLAN, Recorded, honest

from vp.contracts.capabilities import ResearchRequest
from vp.hashing import sha256_hex
from vp.providers.m1_backend import from_every_search, left_out
from vp.providers.ollama import OllamaCloudResearch, joined_research
from vp.scripting import prompts
from vp.scripting.check import show_cards, show_points
from vp.scripting.models import FactCard, Page, ScriptBrief, Sentence, Verdict
from vp.scripting.research import (
    FIRST_PAGES,
    FIRST_SEARCHES,
    MORE_PAGES,
    MOST_CARDS,
    Notes,
    all_cards,
    look_for_gaps,
    rests_on_one_page,
    short_searches,
    unused_strengths,
)
from vp.scripting.stage import understand, write_script
from vp.source_gate import quote_is_in_source

BRIEF = ScriptBrief(
    request="Why does a clay pot keep water cool?",
    style="explainer",
    language="en",
    target_seconds=12,
    chars_per_second=15,
)
SEARCHES = ("clay pot water cooling", "potter Punjab summer sales")
PLANNED = PLAN.model_copy(update={"searches": SEARCHES})
PARAGRAPH = (
    "For a viewer: what are at least six ways, what does a person really do in each of them, "
    "where, and what came of it? Give real examples."
)
TEXTS = {
    "blog": "A clay pot has tiny holes. Everybody should buy one today.",
    "news": "Amina from Multan sells forty pots a day. After five hours the water was 9 degrees "
    "cooler than the air.",
    "fish": "Fish farmers in Lahore keep their tanks cool with large pots of clay.",
    "study": "In humid air the effect is weak. A glazed pot does not cool water at all.",
    "bank": "The statistics office counted 1200 potters in the province last year.",
}


def _page(name: str) -> Page:
    return Page(identifier=name, url=f"https://{name}.example/x", title=name, text=TEXTS[name])


def _note(page: str, quote: str, role: str = "what", fact: str = "A fact") -> dict[str, Any]:
    return {"source_id": page, "quote": quote, "fact": fact, "role": role, "about": "pots"}


NOTES = {
    "blog": _note("blog", "A clay pot has tiny holes."),
    "news": _note("news", "Amina from Multan sells forty pots a day.", "person"),
    "fish": _note("fish", "Fish farmers in Lahore keep their tanks cool with large pots of clay."),
    "study": _note("study", "In humid air the effect is weak.", "limit"),
    "bank": _note("bank", "The statistics office counted 1200 potters in the province last year."),
}
KINDS = {"blog": "blog", "news": "news", "fish": "off", "study": "study", "bank": "official"}


def _reads(user: str) -> dict[str, Any]:
    here = [name for name in TEXTS if f"[{name}] {name}" in user]
    return {
        "pages": [{"source_id": n, "kind": KINDS[n]} for n in here],
        "cards": [NOTES[n] for n in here],
    }


# --- The searches ---------------------------------------------------------------------------------


def test_a_search_is_short_and_a_paragraph_is_none() -> None:
    raw = [PARAGRAPH, " clay  pot cooling ", "Clay pot cooling", "گھڑے کا پانی ٹھنڈا کیوں", 7]
    assert short_searches(raw, 6)[:2] == ("clay pot cooling", "گھڑے کا پانی ٹھنڈا کیوں")
    assert short_searches(["one", "two", "three"], 2) == ("one", "two")
    assert short_searches(["Clay Pot cooling", "new"], 6, ["clay pot cooling"]) == ("new",)


def test_the_planner_writes_searches_beside_its_questions() -> None:
    reply = {
        "audience": "all",
        "promise": "x",
        "tone": "warm",
        "questions": ["Why?"],
        "searches": [*SEARCHES, PARAGRAPH],
    }
    planner = Recorded("alpha", understand=reply)
    plan = understand(BRIEF, planner)
    assert plan.searches == SEARCHES and plan.questions == ("Why?",)
    assert "types it into a search engine" in planner.asked[0][1]


# --- Reading and looking for gaps ------------------------------------------------------------------


def test_every_page_is_read_and_the_second_round_reads_only_new_ones() -> None:
    first = [_page(n) for n in ("blog", "news", "fish", "study")]
    reader = Recorded("alpha", cards=_reads)
    more = {"things": ["cooling"], "missing": ["how many"], "searches": ["potters Punjab number"]}
    planner = Recorded("alpha", gaps={**more, "searches": [*more["searches"], *SEARCHES]})
    notes = look_for_gaps(BRIEF, PLANNED, first, reader, planner)
    assert notes.searches == ("potters Punjab number",), "no search is made twice"
    assert "Fish farmers" not in planner.asked[0][2] and "limit about pots" in planner.asked[0][2]

    saved = Notes.model_validate_json(notes.model_dump_json())
    cards = all_cards(BRIEF, PLANNED, [*first, _page("bank")], saved, reader)
    assert reader.steps() == ["cards", "cards"]
    second = reader.asked[1][2]
    assert "[bank]" in second and "[news]" not in second and "how many" in second
    assert [c.source_id for c in cards] == ["bank", "study", "news", "blog"], "the strongest first"
    assert [c.card_id for c in cards] == ["w1", "w2", "w3", "w4"]
    assert cards[2].role == "person" and cards[2].page_kind == "news"


def test_many_pages_are_read_a_few_at_a_time() -> None:
    pages = [
        Page(identifier=f"p{n}", url=f"https://p{n}.example", title="t", text="x") for n in range(9)
    ]
    reader = Recorded("alpha", cards={"pages": [], "cards": []})
    look_for_gaps(BRIEF, PLANNED, pages, reader, Recorded("alpha", gaps={}))
    assert [user.count("https://p") for _, _, user in reader.asked] == [4, 4, 1]


def test_the_better_research_has_a_fixed_number_of_paid_calls() -> None:
    """The document names it: at most 12 searches, and six calls that read and look for gaps."""
    pages = [
        Page(identifier=f"p{n}", url=f"https://p{n}.example", title="t", text="x")
        for n in range(FIRST_PAGES + MORE_PAGES)
    ]
    reader = Recorded("alpha", cards={"pages": [], "cards": []})
    many = [f"search {n}" for n in range(30)]
    planner = Recorded("alpha", gaps={"searches": many})
    notes = look_for_gaps(BRIEF, PLANNED, pages[:FIRST_PAGES], reader, planner)
    all_cards(BRIEF, PLANNED, pages, notes, reader)
    assert len(reader.asked) + len(planner.asked) == 6
    assert len(short_searches(many, FIRST_SEARCHES)) + len(notes.searches) == 12


def test_a_quote_that_is_not_there_and_an_unknown_kind_count_for_nothing() -> None:
    reply = {
        "pages": [{"source_id": "news", "kind": "wonderful"}],
        "cards": [NOTES["news"], _note("news", "Amina is the best potter of all.")],
    }
    cards = all_cards(
        BRIEF, PLANNED, [_page("news")], Notes(), Recorded("alpha", cards=lambda _: reply)
    )
    assert [c.quote for c in cards] == [NOTES["news"]["quote"]]
    assert cards[0].page_kind == "blog", "never stronger than somebody said it is"


def test_an_unusable_answer_about_the_gaps_does_not_lose_the_first_round() -> None:
    planner = Recorded("alpha", gaps="I would rather chat")
    notes = look_for_gaps(BRIEF, PLANNED, [_page("news")], Recorded("alpha", cards=_reads), planner)
    assert notes.searches == () and len(notes.given) == 1


@pytest.mark.parametrize(
    ("page", "right", "wrong"),
    [
        ("In May the change was \u22125 percent.", "the change was -5 percent", "was 5 percent"),
        ("Prices rose by 3.5 percent in May.", "by 3.5 percent in May", "5 percent in May"),
        ("They sold 1,200 pots in one year.", "1200 pots in one year", "200 pots in one"),
        ("Between 10-20 people came to see it.", "10-20 people came", "Between 20 people came"),
    ],
)
def test_a_piece_of_a_number_is_no_quote(page: str, right: str, wrong: str) -> None:
    assert quote_is_in_source(right, [{"content": page}])
    assert not quote_is_in_source(wrong, [{"content": page}])


def test_the_checker_sees_when_the_page_denies_the_quote() -> None:
    text = "It is a myth that everybody earns well with pots. Most sellers stop within a year."
    page = Page(identifier="m", url="https://m.example", title="m", text=text)
    reply = {
        "pages": [{"source_id": "m", "kind": "news"}],
        "cards": [_note("m", "everybody earns well with pots")],
    }
    reader = Recorded("alpha", cards=lambda _: reply)
    card = all_cards(BRIEF, PLANNED, [page], Notes(), reader)[0]
    assert card.near.startswith("It is a myth that [...]")
    assert "beside it: It is a myth that" in show_cards([card], near=True)
    assert "myth" not in show_cards([card]) + show_points([card]), "no fact for the writer"
    assert "It proves nothing" in prompts.CHECK


def test_the_only_warning_reaches_the_writer_also_from_the_ninth_page() -> None:
    def page(name: str) -> Page:
        text = " ".join(f"Office {name} counted number{k} of pots sold there." for k in range(5))
        return Page(identifier=name, url=f"https://{name}.example", title=name, text=text)

    def note(name: str, k: int, role: str) -> dict[str, Any]:
        return _note(name, f"Office {name} counted number{k} of pots", role)

    names = [f"o{n}" for n in range(8)]
    given = [note(name, k, "figure") for name in names for k in range(5)]
    given += [note("last", k, "limit" if k == 4 else "figure") for k in range(5)]
    kinds = {**dict.fromkeys(names, "official"), "last": "own_account"}
    cards = all_cards(
        BRIEF,
        PLANNED,
        [page(name) for name in [*names, "last"]],
        Notes(given=tuple(given), kinds=kinds, read=(*names, "last")),
        Recorded("alpha"),
    )
    assert len(cards) == MOST_CARDS and len({c.card_id for c in cards}) == MOST_CARDS
    assert [c.source_id for c in cards if c.role == "limit"] == ["last"]


def test_the_end_is_settled_before_the_first_line_is_written() -> None:
    gaps = {"goal": "choose a pot", "link": "Amina's stall", "searches": []}
    pages = [_page("news")]
    reader, planner = Recorded("alpha", cards=_reads), Recorded("alpha", gaps=gaps)
    notes = look_for_gaps(BRIEF, PLANNED, pages, reader, planner)
    _, writer = _told({"sentences": WITH_AMINA}, notes)
    for wanted in ("openings", "write"):
        user = next(user for step, _, user in writer.asked if step == wanted)
        assert "the viewer can: choose a pot" in user and "Amina's stall" in user


# --- The script uses what was found ----------------------------------------------------------------


def _card(n: int, page: str, kind: str, role: str = "what") -> FactCard:
    return FactCard(
        card_id=f"w{n}",
        kind="world",
        fact="f",
        quote="q",
        source_id=page,
        page_kind=kind,
        role=role,
    )


def _says(*cards: str) -> list[Sentence]:
    return [Sentence(sentence_id=f"s{n}", text="x", cards=(c,)) for n, c in enumerate(cards)]


def test_what_the_script_leaves_out_is_named() -> None:
    cards = [
        _card(1, "blog", "blog"),
        _card(2, "news", "news", "person"),
        _card(3, "study", "study", "limit"),
        _card(4, "shop", "trade", "person"),
    ]
    left = " ".join(unused_strengths(_says("w1"), cards))
    assert "1 page(s) only" in left and "real people" in left and "goes wrong" in left
    assert unused_strengths(_says("w1", "w2", "w3"), cards) == []
    # A success that a shop tells about its customer is no person whom the script misses.
    assert "real people" not in " ".join(unused_strengths(_says("w1"), [cards[0], cards[3]]))
    # Scripts and notes from before know no kinds and are left alone.
    plain = [c.model_copy(update={"page_kind": ""}) for c in cards]
    assert unused_strengths(_says("w1"), plain) == []
    assert "limit about the subject, page: study" in show_points(cards)
    assert "page:" not in show_points(plain)


def test_two_addresses_of_one_publisher_are_one_source() -> None:
    cards = [_card(1, "news", "news"), _card(2, "news2", "news"), _card(3, "blog", "blog")]
    pages = [
        _page("news"),
        Page(identifier="news2", url="https://news.example/y", title="", text="Another text here."),
        _page("blog"),
    ]
    assert rests_on_one_page(_says("w1", "w2"), cards, pages) is True
    assert rests_on_one_page(_says("w1", "w3"), cards, pages) is False
    accepted = Verdict(item_id="s0", text="x", status="supported", cards=("w1",))
    assert rests_on_one_page([accepted], cards, pages) is True, "what the checker accepted counts"


FROM_THE_BLOG = [
    {"text": "Look at this old pot.", "cards": [], "importance": 5},
    {"text": "Its wall is full of tiny holes.", "cards": ["w3"], "importance": 5},
    {"text": "Which one is in your kitchen?", "cards": [], "importance": 4},
]
WITH_AMINA = [
    FROM_THE_BLOG[0],
    {"text": "Amina from Multan sells forty a day.", "cards": ["w2"], "importance": 5},
    {"text": "In humid air it is weak.", "cards": ["w1"], "importance": 5},
    FROM_THE_BLOG[1],
    FROM_THE_BLOG[2],
]


def _told(write_again: Any, notes: Notes | None = None) -> tuple[Any, Recorded]:
    support = {"holes": "w3", "Amina": "w2", "humid": "w1"}

    def check(user: str) -> dict[str, Any]:
        data = honest(user)
        for item in data["items"]:
            line = user.split(f"[{item['id']}] ", 1)[1].splitlines()[0]
            card = next((c for word, c in support.items() if word in line), None)
            item.update(verdict="supported" if card else "no_fact", cards=[card] if card else [])
        return data

    writer = Recorded(
        "alpha",
        cards=_reads,
        openings={"openings": [{"title": "Pots", "spoken_line": "Look", "first_picture": "Pot"}]},
        write={"sentences": FROM_THE_BLOG},
        write_again=write_again,
        read_aloud={"items": []},
    )
    pages = [_page(n) for n in ("blog", "news", "study")]
    result = write_script(
        BRIEF.model_copy(update={"target_seconds": 30}),
        PLANNED,
        pages,
        reader=writer,
        writer=writer,
        checker=Recorded("beta", pick={"choice": 1}, check=check, ear={"items": []}),
        notes=notes or Notes(things=("a pot seller",)),
    )
    return result, writer


def test_a_script_without_the_best_notes_is_written_once_more() -> None:
    result, writer = _told({"sentences": WITH_AMINA})
    assert "Amina from Multan sells forty a day." in [s.text for s in result.sentences]
    assert writer.steps().count("write_again") == 1
    asked = next(user for step, _, user in writer.asked if step == "write_again")
    assert prompts.STRONGER in asked and "real people" in asked
    assert prompts.WRITE_AGAIN not in asked, "nobody lost the thread"
    assert "suggests telling these" in asked and "a pot seller" in asked
    assert result.for_readers == ()


@pytest.mark.parametrize("again", [{"sentences": FROM_THE_BLOG}, "I would rather chat"])
def test_a_script_from_one_page_never_goes_on_without_a_person(again: Any) -> None:
    result, _ = _told(again)
    assert [s.text for s in result.sentences] == [s["text"] for s in FROM_THE_BLOG]
    assert "comes from one publisher" in result.for_readers[0].reason


# --- The research step ------------------------------------------------------------------------------


def _made(*searches: tuple[str, list[str]]) -> dict[str, Any]:
    return {
        "output": [
            {
                "type": "openrouter:web_search",
                "action": {"query": q, "sources": [{"url": u} for u in urls]},
            }
            for q, urls in searches
        ]
    }


def test_the_best_page_of_every_search_comes_first() -> None:
    payload = _made(("one", ["a1", "a2", "a3"]), ("two", ["b1", "b2"]), ("three", ["c1", "a1"]))
    hits = [{"url": u} for u in ("a1", "a2", "a3", "b1", "b2", "c1", "z")]
    assert [h["url"] for h in from_every_search(payload, hits)] == [
        "a1",
        "b1",
        "c1",
        "a2",
        "b2",
        "a3",
        "z",
    ]
    assert from_every_search({}, hits) == hits


def test_a_search_that_was_left_out_is_known_by_its_words() -> None:
    queries = ["one", "two", "three"]
    assert left_out(_made(("Three", []), ("one", [])), queries, True) == ["two"]
    assert left_out(_made(("1", []), ("2", []), ("3", [])), queries, True) == []
    assert left_out(_made(("first", []), ("2", [])), queries, True) == ["one"]


def _research(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answers: list[dict[str, list[str]]],
    **policy: Any,
) -> tuple[dict[str, Any], list[str], list[str]]:
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("VP_M1_MODEL", "openai/gpt-6-luna")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    tag = "b" + sha256_hex(str(tmp_path).encode())[:8]
    read: list[str] = []
    asked: list[str] = []

    def full(name: str) -> str:
        site, _, page = name.partition("/")
        return f"https://{site}.{tag}.example.com/{page}"

    def handler(call: httpx.Request) -> httpx.Response:
        if call.method == "GET":
            name = f"{call.url.host.split('.')[0]}{call.url.path}"
            read.append(name)
            words = " ".join(f"{name.replace('/', '')}w{k}" for k in range(60))
            text = " ".join(
                f"This is sentence {k} of the page {name}, and it is long." for k in range(12)
            )
            return httpx.Response(
                200, headers={"content-type": "text/html"}, text=f"<p>{text}</p><p>{words}.</p>"
            )
        asked.append(call.content.decode())
        found = answers[len(asked) - 1]
        urls = list(dict.fromkeys(full(u) for us in found.values() for u in us))
        notes = [{"type": "url_citation", "url": u, "title": "t"} for u in urls]
        message = {
            "type": "message",
            "content": [{"type": "output_text", "text": "x", "annotations": notes}],
        }
        made = _made(*((q, [full(u) for u in us]) for q, us in found.items()))["output"]
        usage = {"input_tokens": 10, "output_tokens": 10, "cost": 0.01}
        return httpx.Response(
            200, json={"model": "openai/gpt-6-luna", "output": [*made, message], "usage": usage}
        )

    known = [full(u) for u in policy.pop("known", ())]
    ctx = make_ctx(tmp_path, tag, httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_x",
            topic=f"pots {tag}",
            queries=("one", "two"),
            format_policy={
                "script_style": "explainer",
                "language": "en",
                "known_urls": known,
                **policy,
            },
        )
    )
    return result, read, asked


def test_the_better_research_reads_from_every_search_and_three_pages_of_one_paper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    many = [f"paper/{n}" for n in range(5)]
    answers = [{"one": many, "two": ["q/1", "r/1", "s/1", "old/1"]}]
    result, read, asked = _research(tmp_path, monkeypatch, answers, read_pages=5, known=["old/1"])
    assert read == ["paper/0", "q/1", "paper/1", "r/1", "paper/2"], read
    assert len(result["sources"]) == 5 and len(asked) == 1


def test_a_search_the_model_left_out_is_made_after_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = [{"one": ["a/1", "b/1"]}, {"two": ["c/1"]}]
    _, read, asked = _research(tmp_path, monkeypatch, answers, read_pages=12)
    assert len(asked) == 2 and "- two" in asked[1] and "- one" not in asked[1]
    assert read == ["a/1", "c/1", "b/1"], "each search brings its best page first"


def test_without_the_better_research_the_step_reads_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = [{"one": [f"paper/{n}" for n in range(3)] + ["b/1", "c/1"], "two": []}]
    _, read, _ = _research(tmp_path, monkeypatch, answers)
    assert read == ["paper/0", "paper/1", "b/1", "c/1"]


def test_two_rounds_become_one_with_every_page_once() -> None:
    def source(name: str) -> dict[str, Any]:
        return {
            "url": f"https://{name}.example/x",
            "identifier": f"src_{name}",
            "retrieved_at": "2027-01-01",
            "title": name,
            "publisher": "p",
            "content_sha256": "x",
            "publication_date": "2026-05-01",
        }

    first = {
        "sources": [source("a")],
        "raw": "A",
        "unresolved_risks": ["r1"],
        "research_summary": {"queries": ["one"]},
    }
    second = {
        "sources": [source("a"), source("b")],
        "raw": "B",
        "unresolved_risks": ["r2"],
        "research_summary": {"queries": ["two"]},
    }
    both = joined_research(first, second)
    assert [s["identifier"] for s in both["sources"]] == ["src_a", "src_b"]
    assert both["unresolved_risks"] == ["r1", "r2"] and both["raw"] == "A\n\nB"
    summary = both["research_summary"]
    assert summary["queries"] == ["one", "two"] and summary["distinct_domain_count"] == 2


# --- The whole pipeline ----------------------------------------------------------------------------


def _better(system: str, user: str) -> dict[str, Any]:
    if system.startswith("A client asks"):
        return {**connected._reply(system, user), "searches": list(SEARCHES)}
    if system.startswith("Read the saved pages for a video"):
        cards = connected._reply("Read the saved pages", user)["cards"]
        here = [c for c in cards if f"[{c['source_id']}]" in user]
        kinds = [{"source_id": c["source_id"], "kind": "news"} for c in here]
        return {"pages": kinds, "cards": [{**c, "role": "what"} for c in here]}
    if system.startswith("You are the editor of a short video"):
        return {"things": [], "missing": ["glazed pots"], "searches": ["glazed pot cooling"]}
    return connected._reply(system, user)


def test_the_pipeline_searches_twice_and_the_script_uses_both_rounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    policies: list[dict[str, Any]] = []
    whole = connected._PageResearch.execute

    def one_page_each(self: Any, request: Any) -> dict[str, Any]:
        policies.append(request.format_policy)
        name = "p1" if len(policies) == 1 else "p2"
        with monkeypatch.context() as patch:
            patch.setattr(connected, "PAGES", {name: connected.PAGES[name]})
            return whole(self, request)

    monkeypatch.setattr(connected._PageResearch, "execute", one_page_each)
    steps: list[str] = []

    def watch(system: str, user: str) -> dict[str, Any]:
        steps.append(system[:24])
        return _better(system, user)

    report, bundle, _, _ = connected._run(tmp_path, monkeypatch, reply=watch)
    assert report.status == "waiting_approval"
    assert connected._PageResearch.asked == [SEARCHES, ("glazed pot cooling",)]
    assert policies[0]["read_pages"] == 12 and "known_urls" not in policies[0]
    assert policies[1]["known_urls"] == ["https://p1.example/pots"]
    pages = {row["source_url"] for row in bundle["claim_map"] if row["status"] == "supported"}
    assert pages == {"https://p1.example/pots", "https://p2.example/pots"}
    assert steps[1].startswith("Read the saved pages") and steps[2].startswith("You are the editor")
    assert sum(s.startswith("Read the saved pages") for s in steps) == 2


def test_with_nothing_missing_there_is_no_second_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")

    def content(system: str, user: str) -> dict[str, Any]:
        data = _better(system, user)
        return {**data, "searches": []} if "missing" in data else data

    report, _, _, _ = connected._run(tmp_path, monkeypatch, reply=content)
    assert report.status == "waiting_approval"
    assert connected._PageResearch.asked == [SEARCHES]


def test_a_saved_plan_without_searches_asks_its_questions_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    connected._run(tmp_path, monkeypatch)
    assert connected._PageResearch.asked == [
        ("Why does a clay pot cool water?", "When does it fail?", "What else?")
    ]
    assert "searches" not in json.dumps(connected._PageResearch.asked)
