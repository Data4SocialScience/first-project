# Task 16 visuals handoff

The requested handoff file was missing at task start. See AGENTS.md for commands.

Visual intents are carried from the editable visual_news.md guide (request/cache
input) through shot planning, Pixabay preview review, timeline clips and gate 2.
Video and photo searches use the same key/allowed hosts documented at
https://pixabay.com/api/docs/ (images: /api/, videos: /api/videos/). Search results
are cached for 24 hours in the adapter's existing cache. Search is bounded to
three queries and two pages per medium, inspecting at most three hits per query.
Strict preview review rejects scores below 8, obvious confusions and wrong sizes.
Photo fallback pans with a fixed overscale/crop. Local number cards quote sourced
script text; map fallback requires representation_rules.owner_map_path supplied
by the owner. No geography or figures are invented.

The compiler and edit QC retain source identity independently of artifact ID.
Owner stock_curation.allow_reuse is the only explicit repeat override; gate 2
flags it. News beats have requested and actual wide/medium/close sizes; cuts use
word pauses/starts within size/style bounds, section crossfades use 0.3 seconds.
Unfillable precise coverage fails before narration; no unrelated substitute is
chosen. An insufficient set of narration-aligned boundaries fails before render.

Real acceptance requires a new Hormuz/petrol-price job, human run authorization,
and the owner's approvals at gates 1 and 2. No live acceptance has been claimed.
