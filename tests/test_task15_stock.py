from vp.providers.pixabay import (
    excluded,
    parse_stock_picture_scores,
    rank_pixabay_hits,
    scene_stock_query_groups,
    select_stock_video,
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
    # Disaster tags are no longer hard-skipped in core ranking; news policy passes them
    # via exclude_terms into select_clip instead.
    accident_tags = "oil tanker, accident, crash, wreckage"
    assert rank_pixabay_hits(
        [{**hits[2], "id": 4, "tags": accident_tags}], "oil tanker", shot_length_s=4
    )
    assert excluded(accident_tags, ["accident", "crash", "wreckage"])
    assert excluded("refinery, abandoned, ruins", ["abandoned", "ruins"])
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
    from types import SimpleNamespace

    from vp.providers import pixabay

    monkeypatch.setattr(
        pixabay, "ffprobe", lambda path: SimpleNamespace(has_video=True, duration_s=14)
    )
    monkeypatch.setattr(
        pixabay, "run_ffmpeg", lambda args, **kwargs: "" if "-t" in args else "freeze_start: 8.2"
    )
    assert not pixabay.stock_video_has_motion(b"clip freezes after eight seconds")
