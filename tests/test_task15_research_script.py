from vp.pipeline import pair_repaired_segments
from vp.providers.ollama import research_queries, split_sentence_into_clauses, url_inferred_date


def test_urdu_research_and_repair_keep_source_and_segment_identity() -> None:
    queries = research_queries("مشرق وسطیٰ میں تیل کی قیمتیں", "ur", "Pakistan", True)
    assert len(queries) == 4
    assert any("Pakistan" in query for query in queries)
    assert any("تیل" in query for query in queries)
    assert url_inferred_date("https://example.org/news/2026/10/25/oil") == "2026-10-25"
    assert split_sentence_into_clauses("تیل کی قیمت بڑھی اور مارکیٹ میں ہلچل آئی۔") == [  # noqa: RUF001
        "تیل کی قیمت بڑھی اور مارکیٹ میں ہلچل آئی"
    ]
    phrase = "اس اضافے کی بڑی وجہ ایران اور امریکہ کے درمیان بڑھتی ہوئی کشیدگی ہے"
    assert split_sentence_into_clauses(phrase) == [phrase]
    before = [
        {"segment_id": "seg_1", "text": "پہلی خبر"},
        {"segment_id": "seg_2", "text": "دوسری خبر"},
    ]
    after = [
        {"segment_id": "seg_2", "text": "دوسری خبر بدلی"},
        {"segment_id": "seg_1", "text": "پہلی خبر"},
    ]
    assert pair_repaired_segments(before, after) == [
        {"before": "دوسری خبر", "after": "دوسری خبر بدلی"}
    ]
