def edit(p,pairs):
    s=open(p,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
    for a,b in pairs:
        assert s.count(a)==1,(p,a,s.count(a)); s=s.replace(a,b)
    open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
edit('src/vp/pipeline.py',[
('''def _presenter_lost(why: str) -> PipelineFailure:
''','''def split_screen_shows_the_person(style: StyleProfile, fmt: str, render_shorts: bool) -> bool:
    """Split screen is built only into the extra vertical video of a long-form job.

    The master stays the stock edit, so a short, or a job without the vertical video,
    would be finished without the person.
    """
    return style.portrait_layout == "presenter_top" and fmt == "long_form" and render_shorts


def _presenter_lost(why: str) -> PipelineFailure:
'''),
('''        "so it was stopped here. Start a new job with presenter off, or with the split-screen "
        "style portrait_presenter_top on a profile that has a presenter.",
''','''        "so it was stopped here. Start a new job with presenter off. The split-screen style "
        "portrait_presenter_top shows the person only in the extra vertical video of a "
        "long-form job, on a profile that has a presenter.",
'''),
('''        self._refuse_if_the_person_cannot_appear(brief, style)
        targets_doc = _targets_document()
''','''        self._refuse_if_the_person_cannot_appear(brief, style, fmt, render_shorts)
        targets_doc = _targets_document()
'''),
('''        self._refuse_a_plan_without_the_person(brief, style, shots_ref)
''','''        self._refuse_a_plan_without_the_person(brief, style, fmt, render_shorts, shots_ref)
'''),
('''                StyleProfile.model_validate(data["style_profile"]),
                _as_ref(data["shots_ref"]),
''','''                StyleProfile.model_validate(data["style_profile"]),
                data["fmt"],
                data["render_shorts"],
                _as_ref(data["shots_ref"]),
'''),
('''    def _refuse_if_the_person_cannot_appear(
        self, brief: dict[str, Any], style: StyleProfile
    ) -> None:
''','''    def _refuse_if_the_person_cannot_appear(
        self, brief: dict[str, Any], style: StyleProfile, fmt: str, render_shorts: bool
    ) -> None:
'''),
('''        planning = self.resolved_bindings.get("shot_planning") or {}
''','''        if style.portrait_layout == "presenter_top":
            if not split_screen_shows_the_person(style, fmt, render_shorts):
                raise _presenter_lost("this job does not make the vertical split-screen video")
            return
        planning = self.resolved_bindings.get("shot_planning") or {}
'''),
('''        if style.portrait_layout != "presenter_top" and planners <= STOCK_ONLY_PLANNERS:
''','''        if planners <= STOCK_ONLY_PLANNERS:
'''),
('''    def _refuse_a_plan_without_the_person(
        self, brief: dict[str, Any], style: StyleProfile, shots_ref: ArtifactRef
    ) -> None:
''','''    def _refuse_a_plan_without_the_person(
        self,
        brief: dict[str, Any],
        style: StyleProfile,
        fmt: str,
        render_shorts: bool,
        shots_ref: ArtifactRef,
    ) -> None:
'''),
('''        if not presenter_asked_for(brief) or style.portrait_layout == "presenter_top":
            return
''','''        if not presenter_asked_for(brief):
            return
        if split_screen_shows_the_person(style, fmt, render_shorts):
            return
'''),
])
edit('tests/test_plan_shows_the_presenter.py',[
('''def _run(pipe: OfflinePipeline, style: str = "fast_explainer", **changes: Any) -> Any:
''','''def _run(
    pipe: OfflinePipeline, style: str = "fast_explainer", *, vertical: bool = False, **changes: Any
) -> Any:
'''),
('''        render_shorts=False,
    )
''','''        render_shorts=vertical,
    )
'''),
('''    assert _run(pipe, style, presenter=presenter).status == "waiting_approval"


''','''    assert _run(pipe, style, vertical=True, presenter=presenter).status == "waiting_approval"


@pytest.mark.parametrize(("fmt", "vertical"), [("long_form", False), ("shorts", True)])
def test_split_screen_without_its_vertical_video_is_refused(
    world: Any, session: Any, fmt: str, vertical: bool
) -> None:
    """The master is the stock edit; only the extra vertical video holds the person."""
    pipe, stages, _ = world
    style = "portrait_presenter_top"
    with pytest.raises(PipelineFailure, match=LOST):
        _run(pipe, style, vertical=vertical, presenter="photo", format=fmt)
    assert stages == []
    # The same for a job that was saved before this check.
    report = _run(pipe, style, vertical=vertical, presenter="off", format=fmt)
    _make_it_an_older_job(pipe, report.job_id)
    _approve(session, report.job_id, "approval1")
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(report.job_id)


'''),
])
