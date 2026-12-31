# What `vp run` hands the presenter step

Platform lead, 28 Dec. Three real files, written by the session driver itself,
not typed by hand. Check them against your step before any money is involved.

| File | What it is |
| --- | --- |
| `brief.example.yaml` | The brief for a real video with a speaking person |
| `run_approvals_JOB.example.json` | Its spend file: owner typed the cap and your share |
| `run_approvals_JOB.test-video.example.json` | The spend file of a test video |

## Who speaks

`presenter: footage` (or `photo`) and the `lipsync` block come from the owner
profile alone. A sentence can ask for a presenter route, but it can never name
a person or point at a settings file: those two values are read from the
profile and from nowhere else. With either missing, or with a stack profile
that does not bind `presenter_person`, the run is refused before it starts and
no money moves.

## What they may cost

`presenter_max_minor` is the owner's own figure in cents, never worked out from
the rate card:

- a real video: they type it in the session, right after they type the cap
  back, and it is refused at the keyboard if it is zero or larger than the cap;
- a test video: it comes from the amount they approved in advance, with
  `vp spend test-budget --amount 3.00 --presenter 1.20`, and a test video with
  a presenter does not start at all until that figure is there.

The figure is **one figure for all the test videos together, not one each**.
The shared record counts what the lips provider has really spent across every
test video and gives the next one only what is left, so the two videos with a
person cannot each have the whole figure. When nothing is left, the next such
video does not start and says so; only the owner can approve more.

The examples use $1.20 for a 60-second video, your own measurement. **The two
planned videos with a person therefore need about $2.40 in all**, since the
owner approves one figure for both; the help of `--presenter` and the command's
own answer say so. A 150-second video needs about $1.50.

Below $0.75 of that figure -- the shortest appearance there is -- a video with a
person does not start at all, rather than paying for its script and voice and
being refused at your step. A typed figure under $0.75 is refused at the
keyboard for the same reason. Above that, too small a figure is still only
refused after the voice is paid for, because only then are the seconds known.

It also fits the day better to run the two on different days, since the highest
cost keeps counting until someone has read the billing page.

There is no separate reservation for your share, as we agreed. The ceiling sits
inside the one total, and your step comes after voice and pictures, so if the
total has run out it is refused before anything is sent.

## The clock

A real video's spend file lasts three hours, as before. A test video's lasts as
long as the owner's approved amount, 24 hours, so your step cannot be refused
an hour into a run by a clock that has nothing to do with the money. That is the
`expires_at` difference between the two JSON files.

`PRESENTER_FOLDER_NAME` and the settings path are placeholders; the owner's own
profile carries the real ones.
