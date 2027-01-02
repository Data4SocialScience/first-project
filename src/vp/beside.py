"""The speaking person shares the screen: full, then at one side with information, then gone.

`vp.adapters.lipsync_person` decides which shots show the person. Here some of those shots last a
little longer, and for their second part the person glides to one half of the screen. On the other
half stands the next picture, or the words that are being spoken. Then the next picture takes the
whole screen. It stays one shot of the person, so the lips are one piece and are made for exactly
its seconds. Nothing is ever laid over the face, and nothing fades into it.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations, pairwise
from typing import Any

from vp.moments import OPENED_S, OPENING_S, SWING_S
from vp.recipes import plan_passes, planned_share

Row = dict[str, Any]

# What may be bought: the seconds on screen and half a second before and after each appearance.
# The moving picture of a person lasts 25.6 s, however long the film is; after that it runs backwards.
BOUGHT_SHARE, BOUGHT_AROUND_S, MOVING_S = 0.41, 1.0, 25.6
FEWEST_TIMES = 3
WANTED_TIMES = 2  # shots in which the person also stands at the side
WANTED_S, LEAST_S, MOST_S = 4.8, 3.9, 5.8  # a shot in which the person also stands at the side
ALONE_S = 1.3  # first the person has the whole screen
BESIDE_LEAST_S = 1.9  # with the way there and the way out
NEXT_LEAST_S = 1.9  # what is left of the next picture on the whole screen
LAST_WORD_S = 0.8  # the last word beside the person is read before the next picture comes
OWN_WORDS_MAY_COST, OWN_WORDS_FLOOR = 0.1, 0.8
CALM_AROUND_S = 0.5  # no swing so close to another scene
CALM_AFTER_S = 0.7  # the next picture comes in calmly only if it then stands there for a moment


def is_person(row: Row) -> bool:
    return row.get("visual_source") == "avatar"


def _ends(row: Row) -> float:
    return float(row["timeline_start_s"]) + float(row["target_duration_s"])


def bought_s(plan: Sequence[Row]) -> float:
    """What the lips of this plan would be made for."""
    shown = [float(r["target_duration_s"]) for r in plan if is_person(r)]
    return sum(shown) + BOUGHT_AROUND_S * len(shown)


def next_picture(plan: Sequence[Row], index: int) -> Row | None:
    """The picture that follows the person and may already stand beside them."""
    if index + 1 >= len(plan):
        return None
    row = plan[index + 1]
    plain = (row.get("visual_source") or "stock") == "stock" and not row.get("window")
    return row if plain and not row.get("card_kind") else None


def _moments(words: Sequence[dict[str, Any]]) -> list[float]:
    """Where a picture may change: as a word ends."""
    return [round(float(w["end_s"]), 3) for w in words]


def _longer(plan: list[Row], index: int, more: float, joins: float) -> list[Row]:
    """The person stays `more` seconds longer, and the next picture comes that much later."""
    person, after = dict(plan[index]), dict(plan[index + 1])
    person |= {
        "target_duration_s": round(float(person["target_duration_s"]) + more, 3),
        "recipe": "full",
        "emphasis_points": [joins],
    }
    after["timeline_start_s"] = round(float(after["timeline_start_s"]) + more, 3)
    after["target_duration_s"] = round(float(after["target_duration_s"]) - more, 3)
    if after.get("emphasis_points"):
        at = round(after["emphasis_points"][0] - more, 3)
        kept = at >= 1.0
        after["emphasis_points"] = [at] if kept else []
        after["recipe"] = after["recipe"] if kept else "full"
    return [*plan[:index], person, after, *plan[index + 2 :]]


def _without_joins(plan: list[Row]) -> list[Row]:
    """The moment the person moves is a change for the eye, but no step closer."""
    return [
        {**r, "emphasis_points": []} if is_person(r) and r["recipe"] == "full" else r for r in plan
    ]


def _one_less(plan: list[Row]) -> list[Row]:
    """The shortest appearance in the middle shows its own found picture instead."""
    at = [i for i, r in enumerate(plan) if is_person(r)]
    gone = min(at[1:-1], key=lambda i: float(plan[i]["target_duration_s"]))
    return [{**r, "visual_source": "stock"} if i == gone else r for i, r in enumerate(plan)]


def _passes_anyway(plan: list[Row], params: dict[str, Any]) -> bool:
    """The check of the finished film sees the person glide aside, or it does not, each time anew.
    It comes after the lips are paid, so the plan must pass whichever of them it sees."""
    glides = [i for i, r in enumerate(plan) if is_person(r) and r.get("emphasis_points")]
    return all(
        plan_passes(
            [{**r, "emphasis_points": []} if i in unseen else r for i, r in enumerate(plan)], params
        )
        for count in range(len(glides) + 1)
        for unseen in combinations(glides, count)
    )


def _times(plan: Sequence[Row], lasting: float = 0.0) -> int:
    return sum(is_person(r) and float(r["target_duration_s"]) >= lasting for r in plan)


def with_time_beside(plan: list[Row], params: dict[str, Any]) -> list[Row]:
    """Some of the person's shots last long enough to share the screen.

    The person is never bought for longer than in the plan that came in: where there is no room,
    one appearance in the middle gives its seconds to the others. The first and the last appearance
    stay. A change that would spoil the pace of the film or take the pictures away from their words
    is not made.
    """
    if not _times(plan) or params.get("owner_inserts"):
        return plan
    share = BOUGHT_SHARE * float(params["total_duration_s"])
    most = min(share, MOVING_S, bought_s(plan)) + 0.001
    while bought_s(plan) > most and _times(plan) > FEWEST_TIMES:
        plan = _one_less(plan)
    longer = _stretched(plan, params, most)
    if _times(longer, LEAST_S) < WANTED_TIMES and _times(plan) > FEWEST_TIMES:
        fewer = _stretched(_one_less(plan), params, most)
        if _times(fewer, LEAST_S) > _times(longer, LEAST_S):
            return fewer
    return longer


def _stretched(plan: list[Row], params: dict[str, Any], most: float) -> list[Row]:
    """The person's shots as long as they should be, within the seconds that may be bought."""
    share = planned_share(plan, params)
    floor = max(OWN_WORDS_FLOOR, share - OWN_WORDS_MAY_COST)
    ends = _moments(params.get("word_timings", []))
    for index in [i for i, r in enumerate(plan) if is_person(r)]:
        after = next_picture(plan, index)
        begins, lasts = (float(plan[index][k]) for k in ("timeline_start_s", "target_duration_s"))
        if after is None or begins < OPENING_S or abs(_ends(plan[index]) - _start(after)) > 0.01:
            continue
        spare = float(after["target_duration_s"]) - NEXT_LEAST_S
        ways = [0.0] if lasts >= LEAST_S else []
        ways += [round(e - begins - lasts, 3) for e in ends if 0.2 < e - begins - lasts <= spare]
        ways = [more for more in ways if LEAST_S <= lasts + more <= MOST_S]
        for more in sorted(ways, key=lambda m: abs(lasts + m - WANTED_S)):
            longer = _longer(plan, index, more, round(min(2.0, 0.4 * (lasts + more)), 3))
            if (
                bought_s(longer) <= most
                and planned_share(longer, params) >= floor
                and _passes_anyway(longer, params)
            ):
                plan = longer
                break
    return _without_joins(plan)


def _start(row: Row) -> float:
    return float(row["timeline_start_s"])


def _spans(plan: Sequence[Row]) -> list[tuple[float, float]]:
    """When a text or a scene stands on the screen."""
    return sorted(
        (at, at + float(g.get("hold_s", 2.6)))
        for r in plan
        for g in r.get("graphics") or []
        for at in [_start(r) + float(g.get("at_s", 0.0))]
    )


def _soon(plan: Sequence[Row], cut: float) -> bool:
    """A scene begins as this picture does: it is the change, a second one would be too much."""
    return any(cut - 0.01 <= begins < cut + CALM_AFTER_S for begins, _ in _spans(plan))


def _list_beside(row: Row, graphic: dict[str, Any]) -> dict[str, Any] | None:
    """A list that stood somewhere round the person gets a half of its own."""
    lasts, at = float(row["target_duration_s"]), float(graphic.get("at_s", 0.0))
    times = [at + t for t in graphic.get("item_times_s") or ()]
    begins = at - 0.35 if at - 0.35 >= ALONE_S else 0.0
    if len(times) != len(graphic["items"]) or lasts - times[-1] < LAST_WORD_S:
        return None
    if lasts - begins < BESIDE_LEAST_S or OPENED_S < _start(row) + begins < OPENING_S:
        return None
    lines = {
        "lines": list(graphic["items"]),
        "times_s": [round(max(0.0, t - begins), 3) for t in times],
    }
    return {
        "template": "moment",
        "moment": {"kind": "beside", **lines},
        "at_s": round(begins, 3),
        "hold_s": round(lasts - begins, 3),
    }


def beside_scenes(plan: list[Row], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Fill the other half of the screen, and swing back to the person. Changes the rows.

    Words that the AI editor wished there are already in the plan (`vp.moments`)."""
    if params.get("owner_inserts"):
        return []
    made: list[dict[str, Any]] = []

    def note(row: Row, graphic: dict[str, Any], reason: str) -> None:
        at = _start(row) + graphic["at_s"]
        moment = graphic["moment"]
        made.append(
            {
                "kind": moment["kind"], "from_s": round(at, 2),
                "to_s": round(at + graphic["hold_s"], 2), "words": list(moment.get("lines", ())),
                "reason": reason,
            }
        )  # fmt: skip

    words = [round(float(w["start_s"]), 3) for w in params.get("word_timings", [])]
    for index, row in enumerate(plan):
        if not is_person(row):
            continue
        graphics = list(row.get("graphics") or [])
        for n, graphic in enumerate(graphics):
            if graphic.get("template") == "list" and (shown := _list_beside(row, graphic)):
                graphics[n] = shown
                note(row, shown, "its names beside the person")
        begins, lasts = _start(row), float(row["target_duration_s"])
        after = next_picture(plan, index)
        calm = not _soon(plan, begins + lasts)
        if calm and not graphics and after and lasts >= LEAST_S and begins >= OPENING_S:
            wanted = 0.36 * lasts
            near = [w - begins for w in words if ALONE_S <= w - begins <= lasts - BESIDE_LEAST_S]
            at = min(near, key=lambda t: abs(t - wanted), default=wanted)
            shown = {
                "template": "moment", "moment": {"kind": "beside"},
                "at_s": round(at, 3), "hold_s": round(lasts - at, 3),
            }  # fmt: skip
            graphics.append(shown)
            note(row, shown, "the next picture beside the person")
        if graphics:
            row["graphics"] = graphics
    turn = 0
    for index, row in enumerate(plan):
        for graphic in row.get("graphics") or []:
            moment = graphic.get("moment") or {}
            if moment.get("kind") != "beside":
                continue
            moment["look"] = ("left", "right")[turn % 2]  # where the information stands
            turn += 1
            if next_picture(plan, index) is not None and not _soon(plan, _ends(row)):
                moment["pictures_at_s"] = [round(_ends(row) + 0.04, 3)]
    back = 0
    for before, row in pairwise(plan):
        cut = _start(row)
        if not is_person(row) or cut < OPENING_S or abs(_ends(before) - cut) > 0.01:
            continue
        if any(a < cut + CALM_AROUND_S and b > cut - CALM_AROUND_S for a, b in _spans(plan)):
            continue
        swing = {
            "template": "moment",
            "moment": {
                "kind": "swing", "look": "back" if back % 2 else "",
                "pictures_at_s": [round(cut - 0.05, 3), round(cut + 0.05, 3)],
            },
            "at_s": round(cut - SWING_S / 2 - _start(before), 3),
            "hold_s": SWING_S,
        }  # fmt: skip
        before["graphics"] = [*(before.get("graphics") or []), swing]
        note(before, swing, "the person comes back")
        back += 1
    return sorted(made, key=lambda m: float(m["from_s"]))
