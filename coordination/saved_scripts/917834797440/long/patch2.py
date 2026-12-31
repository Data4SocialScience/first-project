import sys
p=sys.argv[1]; t=open(p,encoding='utf-8',newline='').read(); nl='\r\n' if '\r\n' in t else '\n'; t=t.replace('\r\n','\n')
def r(a,b):
    global t; assert t.count(a)==1,(t.count(a),a); t=t.replace(a,b)
r('''    pull: float,
) -> list[Unit] | None:
    """Cheapest set of cuts: near the wanted length, in a pause, with the sentence."""
''','''    pull: float,
    near_s: float = math.inf,
) -> list[Unit] | None:
    """Cheapest set of cuts: near the wanted length, in a pause, with the sentence.

    `near_s` keeps every cut that close to its own sentence, so a long film is not
    searched from end to end for each picture.
    """
''')
r('''        reached = [unreached] * len(moments)
        came: dict[int, int] = {}
''','''        early, late = _around_its_sentence(units, i + 1, wanted_starts, near_s)
        reached = [unreached] * len(moments)
        came: dict[int, int] = {}
''')
r('''            if not rest[i][0] - 1e-6 <= total_s - end <= rest[i][1] + 1e-6:
                continue
''','''            if not rest[i][0] - 1e-6 <= total_s - end <= rest[i][1] + 1e-6:
                continue
            if not early <= end <= late:
                continue
''')
r('''def planned_rhythm(''','''def _around_its_sentence(
    units: list[Unit], index: int, wanted_starts: dict[int, float], near_s: float
) -> tuple[float, float]:
    """The part of the film where shot `index` may start: around its own and the next sentence."""
    if math.isinf(near_s) or index >= len(units):
        return -math.inf, math.inf
    shot = units[index].first
    before = max((k for k in wanted_starts if k <= shot), default=None)
    after = min((k for k in wanted_starts if k >= shot), default=None)
    return (
        -math.inf if before is None else wanted_starts[before] - near_s,
        math.inf if after is None else wanted_starts[after] + near_s,
    )


def planned_rhythm(''')
r('''        cut = _cut(units, bounds, total, quality, sentences, forced, pull)
        if cut is None:
''','''        cut = _cut(units, bounds, total, quality, sentences, forced, pull, NEAR_SENTENCE_S)
        if cut is None:  # a voice that leaves no legal cut there: look everywhere
            cut = _cut(units, bounds, total, quality, sentences, forced, pull)
        if cut is None:
''')
r('''_TRIES = 40
''','''NEAR_SENTENCE_S = 12.0  # a picture this far from its sentence would be wrong anyway
_TRIES = 40
''')
open(p,'w',encoding='utf-8',newline='').write(t.replace('\n',nl))
