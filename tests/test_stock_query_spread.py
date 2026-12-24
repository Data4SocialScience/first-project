import json
import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.providers import pixabay
from vp.visual_story import hard_tag_match

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "coffee_run"


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "visual_query_test"

    def __init__(self):
        self.data = {}
        self.extra = {"run_id": "visual_query_test"}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        )

    def read_bytes(self, aid):
        return self.data[aid]


def _fixture(name):
    return json.loads((FIXTURE_DIR / name).read_text())


def _scene_4():
    script = _fixture("script.json")
    sentence = next(s["text"] for s in script["segments"] if s["segment_id"] == "seg_4")
    plan = _fixture("shot_plan_reply.json")["scenes"][3]
    return {
        **plan,
        "sentence": sentence,
        "context": plan["reason"],
        "shot_size": "medium",
        "exclude_terms": [],
    }


def _video_hit(hit):
    thumb = f"https://cdn.pixabay.com/thumb-{hit['id']}.jpg"
    return {
        **hit,
        "videos": {
            "medium": {
                "url": f"https://cdn.pixabay.com/video-{hit['id']}.mp4",
                "thumbnail": thumb,
                "width": 1920,
                "height": 1080,
                "size": 1000,
            }
        },
    }


def _run(monkeypatch, scene, handler, *, reviews_by_id=None, search_urls=None, reviews=None):
    ctx = MemoryContext()
    search_urls = search_urls if search_urls is not None else []
    reviews = reviews if reviews is not None else []
    reviews_by_id = reviews_by_id or {}
    last_review_id = None

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            search_urls.append(url)
            return {"hits": handler(url)}, None

        def request(self, method, url, **kwargs):
            nonlocal last_review_id
            match = re.search(r"thumb-(\d+)\.jpg", url)
            if method == "GET" and match:
                last_review_id = int(match.group(1))
                reviews.append(last_review_id)
            if method == "POST":
                body = kwargs["json_body"]
                match = re.search(
                    r"Candidate ids in image order: (\[.*?\])\.",
                    body["messages"][0]["content"],
                    flags=re.S,
                )
                assert match is not None
                ids = json.loads(match.group(1))
                reply = [
                    {
                        "id": clip_id,
                        "score": reviews_by_id.get(int(clip_id), 6),
                        "obviously_else": False,
                        "shot_size": "medium",
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reply})}},
                )
            return SimpleNamespace(status=200, body=b"media")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: True)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    return pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=tuple(scene["visual_queries"]),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )


def test_scene_reviews_spread_across_queries_before_page_two(monkeypatch):
    hits = _fixture("pixabay_hits.json")["video:boiling+water"]
    passing = [hit for hit in hits if hard_tag_match(hit, "boiling water", [])]
    queries = ["boiling water", "kettle pouring hot water"]
    by_query = {
        queries[0]: [_video_hit(hit) for hit in passing[:4]],
        queries[1]: [_video_hit(hit) for hit in passing[4:8]],
    }
    query_of_id = {
        hit["id"]: index for index, query in enumerate(queries) for hit in by_query[query]
    }
    requested_pages = []

    def handler(url):
        parts = urlsplit(url)
        params = parse_qs(parts.query)
        if "/videos/" not in parts.path:
            return []
        query = params["q"][0]
        page = int(params.get("page", ["1"])[0])
        requested_pages.append((query, page))
        if page == 1 and params.get("editors_choice", [""])[0] != "true":
            return by_query.get(query, [])
        return []

    scene = {
        **_scene_4(),
        "scene_id": "spread",
        "visual_queries": queries,
        "visual_query": queries[0],
    }
    reviews = []
    _run(monkeypatch, scene, handler, reviews=reviews)

    assert len(reviews) == pixabay._VISUAL_BATCH_SIZE == 8
    assert [query_of_id[clip_id] for clip_id in reviews] == [0, 1, 0, 1, 0, 1, 0, 1]
    # The weak first batch now triggers a second review pass, which searches page
    # two after the eight reviews are collected; keep the check on the first-page
    # search calls that supplied those reviews.
    assert all(page == 1 for _query, page in requested_pages[:4])


def test_video_filters_editor_first_pass_and_cache_keys(monkeypatch):
    hits = _fixture("pixabay_hits.json")["video:boiling+water"]
    by_id = {hit["id"]: hit for hit in hits}
    editor_hit = _video_hit(by_id[105688])
    normal_hit = _video_hit(by_id[4433])
    scene = {
        **_scene_4(),
        "scene_id": "filters",
        "visual_queries": ["boiling water"],
        "visual_query": "boiling water",
    }
    events = []

    def handler(url):
        parts = urlsplit(url)
        params = parse_qs(parts.query)
        events.append(url)
        if "/videos/" not in parts.path:
            return []
        if params.get("editors_choice", [""])[0] == "true":
            return [editor_hit]
        return [normal_hit]

    reviews = []
    _run(
        monkeypatch,
        scene,
        handler,
        reviews_by_id={105688: 5, 4433: 9},
        reviews=reviews,
    )

    assert reviews == [105688, 4433]
    video_urls = [url for url in events if "/videos/" in url]
    assert video_urls
    assert all("video_type=film" in url for url in video_urls)
    editor_urls = [url for url in video_urls if "editors_choice=true" in url]
    assert editor_urls and video_urls.index(editor_urls[0]) == 0
    keys = list(pixabay._SEARCH_CACHE)
    assert len(keys) == 2
    assert sum("ec=true" in key for key in keys) == 1
    assert sum("vt=film" in key for key in keys) == 2


def test_cached_search_reuses_parameter_specific_result(monkeypatch):
    hits = _fixture("pixabay_hits.json")["video:boiling+water"]
    by_id = {hit["id"]: hit for hit in hits}
    normal_hit = _video_hit(by_id[4433])
    scene = {
        **_scene_4(),
        "scene_id": "cached",
        "visual_queries": ["boiling water"],
        "visual_query": "boiling water",
    }

    def handler(url):
        params = parse_qs(urlsplit(url).query)
        if "/videos/" in url and params.get("editors_choice", [""])[0] != "true":
            return [normal_hit]
        return []

    search_urls = []
    _run(
        monkeypatch,
        scene,
        handler,
        reviews_by_id={4433: 9},
        search_urls=search_urls,
    )
    cache = dict(pixabay._SEARCH_CACHE)
    assert search_urls
    assert any("editors_choice=true" in url for url in search_urls)
    assert any("editors_choice=true" not in url for url in search_urls)

    second_urls = []

    class NoSearchClient:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            second_urls.append(url)
            raise AssertionError("cached searches must not hit the network")

        def request(self, method, url, **kwargs):
            if method == "POST":
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {
                                    "score": 9,
                                    "obviously_else": False,
                                    "shot_size": "medium",
                                }
                            )
                        }
                    },
                )
            return SimpleNamespace(status=200, body=b"media")

    ctx = MemoryContext()
    monkeypatch.setattr(pixabay, "ProviderHTTPClient", NoSearchClient)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", cache)
    pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("boiling water",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    assert second_urls == []


def test_setting_rank_prefers_kitchen_kettle_and_excludes_terms(monkeypatch):
    hits = _fixture("pixabay_hits.json")["video:boiling+water"]
    by_id = {hit["id"]: hit for hit in hits}
    scene = _scene_4()
    assert pixabay.setting_tag_overlap(by_id[105688], scene) > pixabay.setting_tag_overlap(
        by_id[47980], scene
    )
    assert pixabay.setting_tag_overlap(by_id[105688], scene) > pixabay.setting_tag_overlap(
        by_id[153663], scene
    )

    scene = {**scene, "scene_id": "ranked", "exclude_terms": ["egg", "campfire"]}
    video_hits = [_video_hit(hit) for hit in hits]

    def handler(url):
        params = parse_qs(urlsplit(url).query)
        if (
            "/videos/" in url
            and params.get("page", ["1"])[0] == "1"
            and params.get("editors_choice", [""])[0] != "true"
        ):
            return video_hits
        return []

    reviews = []
    _run(monkeypatch, scene, handler, reviews=reviews)
    assert reviews
    assert reviews[0] == 105688
    assert 47980 not in reviews
    assert 153663 not in reviews
