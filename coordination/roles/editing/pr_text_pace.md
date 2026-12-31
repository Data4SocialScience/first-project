Pictures stay with their words also with soft fades and the wishes of the director.

**The fault.** The free rehearsal of the merged timing repair (130) showed only 78 % of the film with its own sentence, and with other wishes of the director model 49 %. Below 50 % the edit check stops a film after voice and pictures are paid.

**Why.** In a real film every three pictures are a section, with a soft fade between sections, and two pictures beside a fade may last at most 7.5 s together. That makes the lengths even. The planner found plans with about 97 % own sentence, but their change of pace was 1.63 and the rule asks for 1.75. It did not aim at the rule, it only tried lengths by chance, and found a passing plan late, when leaving a sentence had become cheap. My made-up test films had only two sections, so they did not show it.

**The repair, in `recipes.py`.** The planner aims at the change of pace: it takes a cut that is too even, makes its slowest stretch of three shots slower and its fastest one faster, at the lowest price that gives enough change. The sentences keep their price, so the change happens inside them where possible. The second and third round of the search go without clips side by side, because those bind pictures of different sentences together. No check changed.

**An older hidden fault, repaired with it.** Two pictures beside a soft fade may last 7.5 s together, because such a fade is easily missed. The last three tries of each round drop this limit as an emergency exit, and their plans could win: main breaks the limit in 54 of 168 made-up plans. Such a plan now counts only when no other plan passes.

**A small change in the look.** Where the words of the two pictures beside a fade alone last longer than that limit, and many pictures would otherwise leave their words, the new section begins with a plain cut instead of the 0.3 s fade. The rehearsal film as asked keeps all 5 fades; with two of the six kinds of wishes it keeps 2 of 5. Video 1 keeps its one fade.

**A wish gives way, in `director.py`.** When less than 90 % of the film stands with its own words, and leaving out the wished pace (then also the wished treatments) brings more than 3 points, the wish is left out. A note in the plan says so.

**A stopped film is not lost.** The edit check still stops below 50 %. New test `test_a_stopped_film_goes_on.py`: a whole offline film is stopped by exactly this check (below 50 %) and goes on with `resume`; voice and pictures are not bought again. Made again are the short model calls of the edit and, with a presenter in a wide film, the person's seconds when the new edit moves them (read in the code; to be closed before the first video with a speaking person). The planner's version is raised, so an old plan is not reused.

**Results** (Platform's strict measure, nothing forgiven)

| Wishes for the pace, film of the rehearsal | before | now |
|---|---|---|
| as asked | 78 % | 88 % |
| all normal | 71 % | 91 % |
| calm changed to normal | 67 % | 88 % |
| quick changed to normal | 49 % | 89 % |
| all calm | 72 % | 87 % |
| all quick | 60 % | 92 % |

Test video 1: 98 % with every wish. About 93 % is the most the rehearsal film can reach: its first sentence lasts 7 s with one picture, and the first picture must change within 3.5 s.

28 made-up films with five kinds of wishes each, 140 plans for each style; half of the films have a soft fade after every three pictures, as real films have:

| `task15_news`, 140 plans | before | now |
|---|---|---|
| worst plan (0.3 s forgiven, as in the edit check) | 34 %, the film would have been stopped | 91 % |
| plans below 85 % | 18 | 0 |
| plans below 85 %, strict measure | 26 | 0 |
| plans that break a rhythm rule | 0 | 0 |

- `task16_news`, 140 plans: worst 91 % (strict 86 %), none breaks a rhythm rule. One plan needs the emergency exit (9.7 s beside a fade).
- `calm_documentary`: the seven of these films that can occur in this style all pass, worst 91 %. The other 21 have more pictures than the program orders for that length: three of them have no plan that passes, and one would be stopped by the edit check at 46 %.
- Split screens stay as frequent as before (15 in 84 plans of the main news style).

**Cost:** planning a 20-minute film takes about 5 s of processor time (before 11 s). No paid call is added.

**Tests** on commit `0f37627`: every test file that touches the planner, the edit check or a whole offline film, 589 passed, none failed. Not run: the full suite and a whole free rehearsal. The GitHub checks do not start (billing).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
