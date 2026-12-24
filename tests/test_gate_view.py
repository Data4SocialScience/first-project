"""Gate text uses real field names and refuses a supported claim with no source."""

from __future__ import annotations

from vp.domain.artifacts import cache_key
from vp.gate_view import claim_fields, format_qc, licence_label
from vp.stages import _text_identity


def test_qc_counts_passes_and_names_only_failures() -> None:
    lines = format_qc(
        {
            "proxy": {
                "overall": "pass",
                "checks": [{"check": "width", "passed": True}, {"check": "audio", "passed": True}],
            },
            "edit": {
                "overall": "fail",
                "checks": [
                    {"check": "pacing", "passed": True},
                    {"name": "caption_safe", "passed": False, "message": "margin 0"},
                ],
            },
        }
    )
    text = "\n".join(lines)
    assert "Proxy QC: pass (2/2)" in text
    assert "Edit QC: fail (1/2)" in text
    assert "caption_safe: failed — margin 0" in text
    assert "- width" not in text
    assert "- : passed" not in text


def test_supported_claim_without_a_url_is_not_called_supported() -> None:
    statement, status, title, url = claim_fields(
        {"claim_id": "c1", "status": "supported", "statement": "The harvest grew."},
        [],
    )
    assert statement == "The harvest grew."
    assert status == "NO SOURCE"
    assert title == "unknown"
    assert url == "unknown"


def test_claim_source_id_fills_the_title_and_url() -> None:
    statement, status, title, url = claim_fields(
        {"claim_id": "c1", "status": "supported", "source_ids": ["fixture-1"]},
        [
            {
                "identifier": "fixture-1",
                "title": "Offline fixture source",
                "url": "fixture://offline/source-1",
            }
        ],
    )
    assert statement == "(no statement recorded)"
    assert status == "NO SOURCE"
    assert title == "Offline fixture source"
    assert url == "fixture://offline/source-1"


def test_a_sourced_claim_stays_supported() -> None:
    statement, status, title, url = claim_fields(
        {
            "statement": "Prices rose.",
            "status": "supported",
            "source": "Reuters",
            "source_url": "https://reuters.com/story",
        },
        [],
    )
    assert statement == "Prices rose."
    assert status == "supported"
    assert title == "Reuters"
    assert url == "https://reuters.com/story"


def test_cc0_is_not_printed_as_a_pixabay_fact() -> None:
    assert licence_label({"source_page_url": "unknown", "licence": "CC0-1.0"}) == (
        "fixture, no Pixabay licence"
    )
    assert (
        licence_label(
            {"source_page_url": "https://pixabay.com/videos/tea-1/", "licence": "CC0-1.0"}
        )
        == "Pixabay Content License"
    )


def test_switching_the_text_model_changes_the_cache_key(monkeypatch) -> None:
    def key() -> str:
        return cache_key(
            tenant_id="tenant",
            capability="script_writing",
            contract_version="1",
            adapter_id="ollama_cloud_script",
            adapter_version="1",
            resolved_model=None,
            input_hashes={"request": "abc"},
            quality_params={"parents": [], "params": {}, **_text_identity()},
            seed=None,
            language="en",
            aspect_ratio=None,
            policy_version="1",
        )

    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("VP_M1_MODEL", "gpt-4o")
    gpt4o = key()
    monkeypatch.setenv("VP_M1_MODEL", "gpt-4o-mini")
    mini = key()
    monkeypatch.delenv("VP_M1_MODEL")
    default_model = key()
    assert _text_identity() == {"text_provider": "openai", "text_model": "gpt-4o"}
    monkeypatch.delenv("VP_M1_PROVIDER")
    unset = key()
    assert gpt4o != mini
    assert default_model == gpt4o
    assert unset != gpt4o


def test_claim_backed_by_an_owner_offer_fact_is_from_the_brief() -> None:
    from vp.gate_view import format_claims

    offer = {
        "identifier": "src_offer_2",
        "title": "Offer fact 2",
        "url": None,
        "publisher": "owner_brief",
    }
    web = {"identifier": "src_web", "title": "Elsewhere", "url": None, "publisher": "blog"}
    brief_claim = {
        "status": "supported",
        "statement": "Every value is encrypted.",
        "source_ids": ["src_offer_2"],
    }
    web_claim = {"status": "supported", "statement": "It is popular.", "source_ids": ["src_web"]}

    statement, status, title, url = claim_fields(brief_claim, [offer, web])
    assert (statement, status, title, url) == (
        "Every value is encrypted.",
        "FROM BRIEF",
        "Offer fact 2",
        "your brief",
    )
    # A URL-less source that is not the owner's brief is still flagged.
    assert claim_fields(web_claim, [offer, web])[1] == "NO SOURCE"
    summary = format_claims([brief_claim, web_claim], [offer, web])[0]
    assert "1 from your brief" in summary
    assert "1 without a source URL" in summary
