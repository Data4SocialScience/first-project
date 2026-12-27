# Presenter above footage

Select `style: portrait_presenter_top` in a normal long-form brief to request a
1080×1920 derived portrait edit. The upper 1080×960 panel shows the full narration
presenter master, fitted without cropping. The lower panel shows the existing
stock edit on its original clock. Captions are at least 96 pixels and placed in
the lower panel, away from the presenter's mouth. Narration is mixed once.

Use the existing lip-sync profile and supplied narration inputs documented in
`LIPSYNC_OPERATOR_GUIDE.md`. No extra lip-sync generation is needed merely to
render the layout when the presenter master already exists in the artifact cache.

The shot plan must provide stock coverage for every scene. The offline planner
honors this preset; a production planner returning avatar or generated-image
shots is rejected before Approval 1. This first version does not alter production
prompts or claim improved stock relevance. Stock selection keeps its existing
subject, licensing and uniqueness checks. Missing coverage and pinned inserts
are rejected rather than silently substituted or hidden. Presenter generation
still uses the existing consent, approval and spending controls.

The landscape export remains the stock edit. So the person is only in the extra
vertical video of a long-form brief. When a presenter is asked for, a short, or
`render_short: false`, is refused before the script is paid: the finished video
would have no person. Approval 2 includes a separate
portrait proxy artifact; the final portrait uses that frozen derived timeline.
Review both previews before approving. The top uses contain fitting: landscape
presenters can leave padding within the panel, preserving the full source frame.
This does not perform face tracking or guarantee face size on unsuitable media.

Focused proof:

```sh
uv run pytest -q tests/test_portrait_split.py
```

With the Avatar checkout environment variables from the operator guide set,
the cross-repo simulator exercises the preset through both approval gates:

```sh
uv run pytest -q tests/test_lipsync_pipeline_e2e.py -k automatic_split
```

The pixel test checks panel colors and stock changes, visible caption glyphs,
audio presence and output duration. Simulator media prove geometry and plumbing;
real presenter framing and editorial relevance still require visual review.
