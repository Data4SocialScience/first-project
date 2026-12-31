p='src/vp/pipeline.py'
s=open(p,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
def r(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a)); s=s.replace(a,b)
r('''_AVATAR_PRESENTERS = frozenset({"photo", "footage"})


''','''_AVATAR_PRESENTERS = frozenset({"photo", "footage"})
# These never read `allowed_visual_sources`: every scene they plan is stock footage.
# Take a planner off this list in the change that teaches it to plan the person.
STOCK_ONLY_PLANNERS = frozenset({"ollama_cloud_shot_planner", "example_llm_shot_planner"})


def presenter_asked_for(brief: dict[str, Any]) -> bool:
    """A photo or footage presenter, or lip-sync settings, which only serve one."""
    text = str(brief.get("presenter") or "").strip().lower()
    return text in _AVATAR_PRESENTERS or bool(brief.get("lipsync"))


def _presenter_lost(why: str) -> PipelineFailure:
    return PipelineFailure(
        FailureType.USER_INPUT,
        f"A presenter was asked for, but {why}. The video would be made without the person, "
        "so it was stopped here. Start a new job with presenter off, or with the split-screen "
        "style portrait_presenter_top on a profile that has a presenter.",
    )


''')
r('''        self.resolved_bindings = validate_profile(profile_doc, self.registry, production=True)
        targets_doc = _targets_document()
''','''        self.resolved_bindings = validate_profile(profile_doc, self.registry, production=True)
        self._refuse_if_the_person_cannot_appear(brief, style)
        targets_doc = _targets_document()
''')
r('''            source_error = visual_source_error(v_src, shot_params.get("allowed_visual_sources"))
            if source_error:
                raise PipelineFailure(FailureType.POLICY_BLOCKED, source_error)
''','''            source_error = visual_source_error(v_src, shot_params.get("allowed_visual_sources"))
            if source_error:
                raise PipelineFailure(FailureType.POLICY_BLOCKED, source_error)
        self._refuse_a_plan_without_the_person(brief, style, shots_ref)
''')
r('''        data = self._load_checkpoint(job_id)
        if retry_edit:
''','''        data = self._load_checkpoint(job_id)
        if "shots_ref" in data:
            # A job saved before this check existed must not be finished without the person.
            self._refuse_a_plan_without_the_person(
                data.get("brief") or {},
                StyleProfile.model_validate(data["style_profile"]),
                _as_ref(data["shots_ref"]),
            )
        if retry_edit:
''')
r('''    def _resolve_adapter_candidates(
''','''    def _refuse_if_the_person_cannot_appear(
        self, brief: dict[str, Any], style: StyleProfile
    ) -> None:
        """Before the script is paid: refuse only what is certain from the profile and style."""
        if not presenter_asked_for(brief):
            return
        avatar = self.resolved_bindings.get("avatar") or {}
        if not avatar or avatar.get("not_used"):
            raise _presenter_lost("this profile has no presenter")
        planning = self.resolved_bindings.get("shot_planning") or {}
        planners = {
            planning.get("adapter"),
            *(fallback["adapter"] for fallback in planning.get("fallbacks", ())),
        }
        if style.portrait_layout != "presenter_top" and planners <= STOCK_ONLY_PLANNERS:
            raise _presenter_lost("the shot planner of this profile plans only stock footage")

    def _refuse_a_plan_without_the_person(
        self, brief: dict[str, Any], style: StyleProfile, shots_ref: ArtifactRef
    ) -> None:
        """Read the saved plan itself, so it holds for every planner and for a resumed job."""
        if not presenter_asked_for(brief) or style.portrait_layout == "presenter_top":
            return
        plan = json.loads(self.store.get_bytes(shots_ref.artifact_id).decode("utf-8"))
        if not any(scene.get("visual_source") == "avatar" for scene in plan.get("scenes", [])):
            raise _presenter_lost("no scene of the shot plan shows the person")

    def _resolve_adapter_candidates(
''')
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
