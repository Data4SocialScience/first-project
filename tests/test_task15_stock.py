from vp.providers.pixabay import (
    parse_stock_picture_scores,
    rank_pixabay_hits,
    scene_stock_query_groups,
    select_stock_video,
    stock_rendition,
)


def test_rank_requires_main_subject_before_quality_and_diversity(monkeypatch) -> None:
    hits = [
        {
            "id": 1,
            "tags": "city, cars, road",
            "duration": 20,
            "user": "a",
            "views": 999999,
            "videos": {"medium": {"width": 1920, "url": "https://cdn.pixabay.com/a.mp4"}},
        },
        {
            "id": 2,
            "tags": "oil tanker, ship, sea",
            "duration": 12,
            "user": "a",
            "views": 50,
            "videos": {"medium": {"width": 1280, "url": "https://cdn.pixabay.com/b.mp4"}},
        },
        {
            "id": 3,
            "tags": "oil tanker, vessel, sea",
            "duration": 16,
            "user": "b",
            "views": 1,
            "videos": {"medium": {"width": 1920, "url": "https://cdn.pixabay.com/c.mp4"}},
        },
    ]
    ranked = rank_pixabay_hits(hits, "oil tanker", shot_length_s=4, previous_uploader="a")
    assert [item["id"] for item, _ in ranked] == [3, 2]
    assert all(score >= 0.6 for _, score in ranked)
    assert scene_stock_query_groups(
        "cargo ship", ["cargo ship", "cargo ship port", "ship ocean"]
    ) == (["cargo ship", "cargo ship port"], ['"cargo ship"'])
    accident = {**hits[2], "id": 4, "tags": "oil tanker, accident, crash, wreckage"}
    assert not rank_pixabay_hits([accident], "oil tanker", shot_length_s=4)
    assert not rank_pixabay_hits(
        [{**hits[2], "tags": "refinery, abandoned, ruins"}], "refinery", shot_length_s=4
    )
    crash = {**hits[2], "id": 5, "tags": "plane, crash, wreckage"}
    assert [
        item["id"] for item, _ in rank_pixabay_hits([crash], "plane crash", shot_length_s=4)
    ] == [5]
    assert parse_stock_picture_scores('```json\n{"scores":[{"id":"3","score":9}]}\n```', ["3"]) == {
        "3": 9.0
    }
    assert (
        select_stock_video(
            {
                "large": {"width": 3840, "size": 90_000_000, "url": "large"},
                "medium": {"width": 1920, "size": 20_000_000, "url": "medium"},
            }
        )["url"]
        == "medium"
    )
    videos = {
        "medium": {"width": 1920, "height": 1080, "size": 20_000_000, "url": "wide"},
        "small": {"width": 1080, "height": 1920, "size": 8_000_000, "url": "tall"},
    }
    assert stock_rendition(videos, "9:16")["url"] == "tall"
    assert stock_rendition(videos, "16:9")["url"] == "wide"
    from types import SimpleNamespace

    from vp.providers import pixabay

    monkeypatch.setattr(
        pixabay, "ffprobe", lambda path: SimpleNamespace(has_video=True, duration_s=14)
    )
    monkeypatch.setattr(
        pixabay, "run_ffmpeg", lambda args, **kwargs: "" if "-t" in args else "freeze_start: 8.2"
    )
    assert not pixabay.stock_video_has_motion(b"clip freezes after eight seconds")


def test_paced_plan_falls_back_to_query_words_and_fills_the_shot_budget(monkeypatch) -> None:
    """A 3-scene explainer needs 13 unique clips. An abstract subject alone finds none."""
    import vp.providers.pixabay as pix_mod
    from vp.contracts.base import ArtifactRef
    from vp.contracts.capabilities import StockSearchRequest

    monkeypatch.setattr(pix_mod, "stock_video_has_motion", lambda data: True)
    monkeypatch.setenv("PIXABAY_API_KEY", "fake_key")

    def hit(clip_id: int, tags: str) -> dict[str, object]:
        return {
            "id": clip_id,
            "tags": tags,
            "duration": 12,
            "user": f"user{clip_id}",
            "pageURL": f"https://pixabay.com/videos/id-{clip_id}/",
            "videos": {
                "medium": {
                    "url": f"https://cdn.pixabay.com/video/{clip_id}.mp4",
                    "width": 1920,
                    "height": 1080,
                }
            },
        }

    def hits_for(url: str) -> list[dict[str, object]]:
        if "photovoltaic" in url or "solar+cell" in url:
            return [hit(200 + index, "solar cell, panel, energy") for index in range(10)]
        if "electricity" in url or "power+lines" in url:
            return [hit(300 + index, "electricity grid, power lines") for index in range(10)]
        return [hit(100 + index, "solar panel, roof, energy") for index in range(10)]

    downloads: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def request_json(self, method, url, estimated_minor=0, provider_id=None):
            return {"hits": hits_for(url)}, type("Call", (), {"provider_request_id": "r"})()

        def request(self, method, url, estimated_minor=0, provider_id=None):
            downloads.append(url)
            return type("Resp", (), {"status": 200, "body": b"fake_mp4_bytes"})()

    written: list[str] = []

    class FakeCtx:
        job_id = "job_1"
        tenant_id = "t1"
        stage_ctx = type("SC", (), {"run_id": "r_1"})()

        def __init__(self) -> None:
            self.extra: dict[str, object] = {}

        def write_artifact(
            self, data, media_type=None, adapter_id=None, adapter_version=None, exact_params=None
        ):
            clip_id = str((exact_params or {}).get("provider_clip_id"))
            written.append(clip_id)
            return ArtifactRef(
                artifact_id=f"art_{len(written)}",
                tenant_id="t1",
                object_key=f"t1/art_{len(written)}.mp4",
                sha256=f"hash_{len(written)}",
                media_type=media_type or "video/mp4",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    adapter = pix_mod.PixabayStock()
    adapter.ctx = FakeCtx()
    monkeypatch.setattr(pix_mod, "ProviderHTTPClient", FakeClient)
    orig_cache = dict(pix_mod._SEARCH_CACHE)
    pix_mod._SEARCH_CACHE.clear()

    try:
        request = StockSearchRequest(
            tenant_id="t1",
            job_id="job_1",
            queries=("solar panel", "photovoltaic cells", "electricity grid"),
            aspect_ratio="16:9",
            max_candidates=30,
            scenes=(
                {
                    "scene_id": "scene_1",
                    "main_subject": "solar panel",
                    "visual_query": "solar panel",
                    "visual_queries": [
                        "solar panel",
                        "solar panel roof",
                        "solar panel installation",
                    ],
                },
                {
                    "scene_id": "scene_2",
                    "main_subject": "photovoltaic cells",
                    "visual_query": "photovoltaic cells",
                    "visual_queries": [
                        "photovoltaic cells",
                        "solar cell array",
                        "solar panel cells",
                    ],
                },
                {
                    "scene_id": "scene_3",
                    "main_subject": "electricity grid",
                    "visual_query": "electricity grid",
                    "visual_queries": [
                        "electricity grid",
                        "electric power lines",
                        "electricity pylons",
                    ],
                },
            ),
        )
        adapter.execute(request)
    finally:
        pix_mod._SEARCH_CACHE.clear()
        pix_mod._SEARCH_CACHE.update(orig_cache)

    assert len(written) >= 13, written
    assert len(set(written)) == len(written), written
