# Decisions

What the owner decided. Add new ones at the top of the right list, with the date and the reason if given.

## Decided
- **Leads plan with their own wisdom (owner, 26 Dec):** no micromanaging. Every lead first searches for the best existing work (GitHub, Hugging Face, products, prompts, FFmpeg projects), lists the best parts, and takes what is allowed in a paid product. All planners may work at the same time; the owner talks to each one directly, then the coordinator checks the fit and the owner approves.
- **Few checkpoints (owner, 26 Dec):** a client gives a prompt, and at very few points a person only looks and clicks OK. Everything between runs by itself.
- **Product (owner, 26 Dec): a client-facing SaaS, sold to clients.** The client types one or two sentences in a web front end and gets a finished video, preferably 100% automated. The system researches, writes in a tone that suits the audience, finds or creates pictures, edits (hooks, fast cuts, montage, 4 to 5 windows, sometimes AI footage), renders and publishes. The client can also add an own clip at a chosen time (example: 5 s at 1:34), upload a script and put text on the video.
- **Publishing (owner, 26 Dec): the client confirms the finished video with one click before it is published.** Making the video is otherwise automatic. Until the client product exists, both human approvals in `reference/ACCEPTANCE.md` A3 stay as they are; replacing the script approval with automatic checks still needs the owner's explicit OK when that stage is planned.
- **Bold typographic openings (owner preference, 26 Dec):** sometimes a video opens with large, bold, designed text on the screen as the visual hook, because it is a strong way to catch attention. Sometimes, not in every video. The Editing lead owns it; Script supplies the words, and it must work in Urdu and English, 16:9 and 9:16. This is different from the plain text cards used as filler, which stay unwanted.
- **Three routes in one system (owner, 26 Dec, made clearer the same day):** the user chooses at the start what is on screen: (a) footage only, (b) presenter only for the whole video, for example 2 to 3 minutes, or (c) mixed: the presenter speaks, the picture cuts away to footage and comes back. For (b) and (c) the presenter comes from the user's own earlier video, lip-synced to the new speech (LatentSync), or from one still image that is turned into a talking presenter (LivePortrait, part of the engine repo). "Stills brought to life" in older notes means this talking photo; still pictures with movement as footage are a separate, smaller Visuals topic.
- Daily spend at most $4.00, warning at $3.00, everything together (24 Dec). New agents spend nothing without the owner's OK. The developer may run GPU jobs without asking, and must log them.
- Format is chosen per brief: `long_form` 16:9, `shorts` 9:16. Never both unless asked. Never crop 16:9 to vertical for presenter scenes.
- Presenter: LatentSync 1.6 on Hugging Face Jobs, about $2.50 an hour, segments of 45 s at most, engine pin `f6773290`. LivePortrait is not in the main pipeline yet; the owner wants it as a route (26 Dec). Under the caps, each paid segment reserves $1.63: one per video, two per day.
- Once the daily cap is hit, the kill switch stays on until a person turns it off.
- Merge commits, never squash, with `--match-head-commit <full SHA>`. Stacked pull requests are retargeted to main and merged bottom-up.
- Agents plan first (24 Dec). The coordinator checks routine plans; the owner approves the big ones, starting with Script and Visuals (26 Dec).
- **Everything may move to E, keys, old test results and old videos included** (26 Dec): nothing leaves this computer.
- **The coordinator never writes plans** (26 Dec): quality drops when the coordinator plans for a lead who knows the area better.

## For now: look at again before launch
- Two human approvals (script and final video) while building. In the client product, the script approval needs automatic checks good enough to replace it.
- $4.00 a day suits testing only. A SaaS needs limits per client.
- Presenter consent before upload is postponed until launch.
- `--as-owner` has no login behind it.
- The cap day follows UTC (05:00 in Pakistan).
- Keys on E are readable by every account on this PC. Production needs a proper key store.
- Must be solved: InsightFace `buffalo_l` in the presenter step is non-commercial; presenter consent checked before any upload (postponed by the owner until launch; until then only people with recorded consent); a real private YouTube upload with the synthetic-content label; licensed music; running off the laptop.
