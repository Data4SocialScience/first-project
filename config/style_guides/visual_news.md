# News visual grammar

Plan a visual intent for every spoken sentence or phrase; quote that phrase
exactly in `sentence`. Each beat has wide, medium, then close shots, relating
the fact, its meaning and consequence. Use visible subjects in their context,
not abstract emotions. Supply `main_subject`, `context`, `shot_size`,
`visual_queries` (2-3 short English subject/context searches), `exclude_terms`,
`beat_id`, and `section_id` on each scene. Keep section IDs aligned to the
script outline; do not invent section changes. Respect total duration: wide
4-6s, medium 3-4s, close 2-3s, bounded by the style profile.

An oil tanker is not a yacht or cruise ship; ocean alone is not a strait.
List likely confusions as exclude terms. Stock is illustrative, never evidence
that the pictured people, ship or place were involved in today's events.
When the story names a company, product, service or logo, do not put that name
or the word "logo" in `main_subject` or a query; show the physical setting
around it instead (server room, data centre, network cables, office desks,
screens). A brand mark is not stock footage.
No repeated Pixabay IDs. Prefer another query/page, then a photo. For a
number card, provide `card_text` copied exactly from the sourced sentence
and `card_kind: number`. Never invent figures. A map requires an owner-supplied
map; never manufacture geography or use an unrelated map. Use `card_kind: map`
only when the brief provides an owner map. Cards are fallbacks, not filler.
