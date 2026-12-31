import sys
p=sys.argv[1]; t=open(p,encoding='utf-8',newline='').read(); nl='\r\n' if '\r\n' in t else '\n'; t=t.replace('\r\n','\n')
a=t.index('    scale = total_s / sum(u.weight for u in units)\n    times = sorted(quality)'); b=t.index('def planned_rhythm(')
new='''    scale = total_s / sum(u.weight for u in units)
    moments = sorted({0.0, total_s, *quality, *forced.values()})
    number = {at: n for n, at in enumerate(moments)}
    extras = [quality.get(at, 0.0) for at in moments]
    offered = [number[at] for at in sorted(quality)]
    # For every moment: where the starts of a shot ending there begin, and the shots' lengths
    # (as logarithms). Worked out once, because every shot asks for them again.
    earliest, latest = max(0.0, min(b[0] for b in bounds)), max(b[1] for b in bounds)
    firsts: list[int] = []
    logs: list[list[float]] = []
    for end in moments:
        first = bisect_left(moments, end - latest - 1e-6)
        last = bisect_right(moments, end - earliest + 1e-6)
        firsts.append(first)
        logs.append([math.log(max(end - at, 0.05)) for at in moments[first:last]])

    unreached = math.inf
    costs = [unreached] * len(moments)
    costs[0] = 0.0
    # Which start was best for each end, one table per shot; the path is read back at the end.
    # Copying the whole path at every step made a 20-minute film take minutes to plan.
    came_from: list[dict[int, int]] = []
    rest_lo = rest_hi = 0.0
    rest: list[tuple[float, float]] = []
    for low, high in reversed(bounds):
        rest.append((rest_lo, rest_hi))
        rest_lo, rest_hi = rest_lo + low, rest_hi + high
    rest.reverse()
    for i, unit in enumerate(units):
        lo, hi = bounds[i]
        target = math.log(min(hi, max(lo, unit.weight * scale)))
        if i == len(units) - 1:
            ends = [number[total_s]]
        elif units[i + 1].first in forced:
            ends = [number[forced[units[i + 1].first]]]
        else:
            ends = offered
        sentence = wanted_starts.get(units[i + 1].first) if i + 1 < len(units) else None
        reached = [unreached] * len(moments)
        came: dict[int, int] = {}
        for n in ends:
            end = moments[n]
            if not rest[i][0] - 1e-6 <= total_s - end <= rest[i][1] + 1e-6:
                continue
            a = bisect_left(moments, end - hi - 1e-6)
            b = bisect_right(moments, end - lo + 1e-6)
            before = costs[a:b]
            if not before or min(before) == unreached:
                continue
            lengths = logs[n][a - firsts[n] : b - firsts[n]]
            values = [
                cost + 4.0 * (length - target) ** 2
                for cost, length in zip(before, lengths, strict=True)
            ]
            value = min(values)
            came[n] = a + values.index(value)
            if sentence is not None:
                value += pull * min(8.0, 2.0 * abs(end - sentence))
            reached[n] = value + extras[n]
        if not came:
            return None
        costs = reached
        came_from.append(came)
    path = [number[total_s]]
    for came in reversed(came_from):
        path.append(came[path[-1]])
    path.reverse()
    return [
        replace(u, start_s=moments[s], end_s=moments[e])
        for u, (s, e) in zip(units, itertools.pairwise(path), strict=True)
    ]


'''
t=t[:a]+new+t[b:]; t=t.replace('import math\nimport random','import itertools\nimport math\nimport random',1)
open(p,'w',encoding='utf-8',newline='').write(t.replace('\n',nl))
