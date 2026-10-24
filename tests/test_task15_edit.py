from vp.adapters.builtins.edit_adapters import pause_aligned_cut_times


def test_pause_aligned_cuts_are_varied_and_within_pacing() -> None:
    words = [
        {"word": "a", "start_s": 0.1, "end_s": 0.5},
        {"word": "b", "start_s": 3.3, "end_s": 3.5},
        {"word": "c", "start_s": 7.0, "end_s": 7.2},
        {"word": "d", "start_s": 10.4, "end_s": 10.6},
    ]
    cuts = pause_aligned_cut_times(words, total_s=14.0, shot_count=4, min_shot_s=3.0, max_shot_s=3.7)
    spans = [round(right - left, 2) for left, right in zip(cuts, cuts[1:])]
    assert cuts[0] == 0.0 and cuts[-1] == 14.0
    assert all(3.0 <= span <= 3.7 for span in spans)
    assert len(set(spans)) > 1
    assert any(abs(cut - 3.65) < 0.25 for cut in cuts)
