# Non-Functional Targets & Operational Limits

All non-functional targets live in `config/targets.yaml` (brief §2.4). They are schema-validated defaults rather than compiled constants.

Changing a target requires only a configuration edit: no code change, no migration, and no redeployment of core logic. Invalid values are rejected at startup or job creation.

---

## 1. Resolution Hierarchy & Freezing

Targets resolve in this order:
1. **Built-in Defaults** (`defaults` section in `config/targets.yaml`)
2. **Tenant Overrides** (`per_tenant.<tenant_id>`)
3. **Format Overrides** (`per_format.shorts` or `per_format.long_form`)
4. **Job Overrides** (specified at job creation in the intake payload)

For a CLI job, add `target_overrides` to the YAML brief. For example, a rate
measured from the intended narration voice can be set for that job:

```yaml
target_overrides:
  urdu_chars_per_second: 13.5
```

The resolved rate is passed to script generation and used again after narration.

The resolved target configuration is frozen, hashed, and stored alongside the job record and its artifacts.

---

## 2. Field Reference & Effects

| Field Name | Unit | Default | Component Affected | Description & Enforcement |
|---|---|---|---|---|
| `long_width` / `long_height` | pixels | 1920×1080 | Renderer, Timeline | Long-form master resolution. |
| `long_fps` | frames/sec | 30.0 | Renderer, Timeline | Standard video frame rate for 16:9. |
| `shorts_width` / `shorts_height` | pixels | 1080×1920 | Renderer, Timeline | Shorts master resolution (9:16 vertical). |
| `shorts_fps` | frames/sec | 30.0 | Renderer, Timeline | Frame rate for 9:16 Shorts. |
| `long_target_duration_s` | seconds | 480 (8 min) | Edit Planner | Target editorial duration for long-form content. |
| `long_min_duration_s` / `long_max_duration_s` | seconds | 120 / 1200 | Edit Planner, QC | Permitted range: 2 to 20 minutes. |
| `shorts_target_duration_s` | seconds | 45 | Edit Planner | Target duration for Shorts. |
| `shorts_min_duration_s` / `shorts_max_duration_s` | seconds | 15 / 60 | Edit Planner, QC | Permitted range: 15 to 60 seconds. |
| `daily_long_form_jobs` | count | 3 | Scheduler / Queue | Daily throughput limit on reference machine. |
| `daily_shorts_jobs` | count | 6 | Scheduler / Queue | Daily Shorts throughput limit. |
| `concurrent_master_renders` | count | 1 | Task Queue (`media_cpu`) | Throttles CPU-intensive master encoding. |
| `concurrent_pre_render_jobs`| count | 2 | Task Queue (`api`, `media_cpu`)| Parallel pre-render stages allowed. |
| `intake_to_approval1_s` | seconds | 1200 (20 min) | SLA / Benchmarks | Target machine time from intake to Approval 1. |
| `approval1_to_proxy_s` | seconds | 2700 (45 min) | SLA / Benchmarks | Target machine time from Approval 1 to proxy. |
| `proxy_render_s` | seconds | 900 (15 min) | Renderer | Max allowable render time for 8-min proxy. |
| `master_render_long_s` | seconds | 5400 (90 min) | Renderer | Max allowable render time for 8-min master. |
| `master_render_short_s` | seconds | 900 (15 min) | Renderer | Max allowable render time for 45-s Short. |
| `proxy_width` / `proxy_height`| pixels | 960×540 (540×960)| Renderer | Fast-preset proxy resolution for human review. |
| `cost_cap_long_minor` | cents (minor) | 300 ($3.00) | Spend Ledger | Hard cost cap per long-form video, presenter work included. Never above the daily cap. |
| `cost_cap_short_minor` | cents (minor) | 300 ($3.00) | Spend Ledger | Hard cost cap per Short, presenter work included (same as long-form). Never above the daily cap. |
| `daily_spend_cap_minor` | cents (minor) | 500 ($5.00) | Spend Ledger | Max spend in a sprint (per UTC day while no sprint was written down) across all providers; reaching it triggers the kill switch. Owner decision, 1 Jan 2027. |
| `daily_spend_warn_minor` | cents (minor) | 300 ($3.00) | Spend Ledger | Above this, a clear warning is printed before the next paid call. Never above the daily cap. |
| `currency` | ISO code | "USD" | Spend Ledger | Currency unit for ledger calculations. |
| `avatar_cost_per_accepted_minute_minor` | cents | 60 ($0.60) | Evaluation Harness | Benchmark reference value for avatar cost comparisons. |
| `gen_footage_max_long_s` | seconds | 45 | Edit Planner | Cap on synthetic AI video footage in 16:9. |
| `gen_footage_max_short_s` | seconds | 10 | Edit Planner | Cap on synthetic AI video footage in 9:16. |
| `max_repairs_per_scene` | count | 2 | Generation Lifecycle | Max repair attempts before fallback/review. |
| `loudness_lufs` | LUFS | -14.0 | Audio / Technical QC | Target integrated loudness per EBU R128. |
| `true_peak_dbtp` | dBTP | -1.0 | Audio / Technical QC | Maximum true peak level. |
| `urdu_chars_per_second` | characters/sec | 13.5 | Script, Narration check | Speed used to size an Urdu script. It belongs to the voice in the profiles: Amjid spoke a trial of 20.6 s at 13.2; longer sentences give up to 13.9. |
| `english_chars_per_second` | characters/sec | 16.0 | Script, Narration check | Speed used to size an English script. The voice before Amjid measured 17.0; Amjid's English is not measured. |
| `retention_master_days` | days | 90 | Retention Service | Lifecycle retention for master renders. |
| `retention_proxy_days` | days | 14 | Retention Service | Lifecycle retention for proxies & intermediates. |
| `retention_failed_days` | days | 30 | Retention Service | Lifecycle retention for failed attempt artifacts. |
| `object_store_cap_gb` | gigabytes | 25.0 | Storage Manager | Max storage allocated before evicting cache/intermediates. |
| `min_free_disk_gb` | gigabytes | 8.0 | Storage / Intake | Blocks new job submissions if host free disk drops below limit. |

## Spend limits can only be raised in this repository

`cost_cap_long_minor`, `cost_cap_short_minor`, `daily_spend_cap_minor` and
`daily_spend_warn_minor` are set in `config/targets.yaml`. A brief's
`target_overrides` may lower them and is refused if it tries to raise one.
A lowered `daily_spend_cap_minor` limits only the job it was given to (the
presenter scene lowers its own to $1.80); the shared record, the kill switch
and the $3.00 warning always use the configured value, so one job's smaller
limit can never stop another session.
No per-video cap may be above the daily cap, at any layer. A typed or profile
spend cap in the one-prompt session above the per-video cap stops the session
before any job starts. The day is the UTC calendar day.

The daily cap and the kill switch are counted across every session on the
computer in one record, at `C:\ProgramData\content-engine\spend.db` on Windows
(`fixed_record_path` in `src/vp/ledger/shared.py` holds the place for each
operating system). The place is written in that file and nothing reads it from
the environment, so no variable, brief, prompt or profile can move it and every
Windows account on the computer counts against the same limit and the same kill
switch. Making the record writable by a second Windows account is one
administrator command, which `vp spend init` prints. While the record is
missing, damaged, locked or unwritable, no paid call is made.

`vp spend videos <runs folder>` shows what each video cost and how long each step took,
with the runs that stopped, and `--out` writes it as a table with one line per video. It
is made anew each time from what the runs saved and compared with the shared record;
it changes neither. Rehearsals are left out.

The owner can raise the daily cap for one day with one sentence in the chat (owner
decision, 28 Dec 2026), for example "you can use $7.50 today". Whoever got the message
writes it down with `vp spend raise-day --to 7.50 --chat-words "<the message>"
--chat-time <when> --recorded-by <who>`. The figure is the day's new limit in all, at
most $10.00, and has to stand in the owner's words. It counts for the UTC day of the
message (05:00 to 05:00 in Pakistan), or with `--day` for the next one, and ends by
itself. It stands in the shared record and is read in the same locked step as the day's
total. The limit for one video, the amount for test videos and a kill switch that is
already on do not change.

**One sprint, not one day (owner, 1 Jan 2027: "Now the rule is $4 per sprint. Disregard of
the day").** From the owner's first words about a sprint on, `daily_spend_cap_minor` and
`daily_spend_warn_minor` hold for the whole sprint, over as many days as it lasts. Whoever got
the message writes it down with `vp spend new-sprint --chat-words "<the message>" --chat-time
<when> --recorded-by <who>`. Everything any session paid since that moment counts, also when
it is written down later. What was reserved earlier and never sent counts too, because its
money would leave now. Only the owner's next message about a "new sprint" or the "next sprint"
begins the next one: no clock and no lead does. `vp spend status` says which sprint counts,
since when and how much is left. More money for one sprint: `vp spend raise-sprint`, with the
same rules as for a day. While no sprint was ever written down, the limit holds for a day, as
described above and below.

**The coordinator approves test runs, up to $5.00 in a sprint (owner, 1 Jan 2027: "the
coordinator can approve up to $5 per sprint. No need to ask the owner").** The limit of a
sprint is $5.00 since then. The coordinator's message names the run and its highest cost, and
whoever starts the run writes it down:

`vp spend test-budget --amount 1.90 --coordinator-words "APPROVED by the coordinator: test
video 3, at most $1.90" --chat-time <when> --recorded-by <who>`

The record and the spend file of the video call it the coordinator's approval under that rule,
never the owner's. It is refused when it does not fit what is left of the $5.00 in this sprint
(all leads together, also when the owner raised the sprint), one video's limit or the $10.00 of
all test videos, and while no sprint counts. It is good for 24 hours and for one run: the first
one that uses it keeps it, and a stopped run that needs more gets a new approval. The owner's
own words still work as before (`--chat-words`) and go before it. Only they begin a sprint,
allow more than $5.00 in one and set money aside for a speaking person.

Money counts on the UTC day a call is **sent**, not the day it was reserved. A
reservation that waited overnight — for the kill switch, for an approval, or
because the computer stopped between writing the record and saving the job
database — is moved onto today when it is sent, and has to fit today's limit;
passing it turns the kill switch on, exactly as a reservation does. A row whose
outcome was already recorded (`RECONCILING`, `SETTLED`) is never moved: a call
did go out for it, and its money belongs to the day it went out on.

A reservation that was refused before anything was sent is given back to the day
by itself, and `vp spend release <entry> --by <name> --reason <why>` gives back
one that a stopped session left behind. Only a reservation still `RESERVED` is
given back: that state is reached before any request leaves, so nothing can have
been charged. `SUBMITTED` and `RECONCILING` stay counted and are settled by hand.
`vp spend status` lists what is still reserved and unsent. See `vp spend --help`.
