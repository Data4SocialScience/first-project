from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/scripting/adapters.py",
('''__all__ = [
    "EVIDENCE",
    "PLAN",
    "SCRIPT",
    "SCRIPT_STAGE_ADAPTERS",
    "new_stage_is_on",
    "research_size",
]
''','''__all__ = ["EVIDENCE", "PLAN", "SCRIPT", "SCRIPT_STAGE_ADAPTERS", "new_stage_is_on"]
'''),
("from vp.scripting.stage import research_size, understand, write_script\n","from vp.scripting.stage import understand, write_script\n"))
edit("src/vp/providers/__init__.py",
("from vp.providers.youtube import YouTubePrivatePublisher\n","from vp.providers.youtube import YouTubePrivatePublisher\nfrom vp.scripting.adapters import SCRIPT_STAGE_ADAPTERS\n"),
('''    "youtube_private": YouTubePrivatePublisher,
}''','''    "youtube_private": YouTubePrivatePublisher,
    # Registered, but used only when VP_SCRIPT_STAGE=new.
    **SCRIPT_STAGE_ADAPTERS,
}'''))
edit("src/vp/pipeline.py",
("from vp.media.graphics import CAPTION_TEMPLATES\n","from vp.media.graphics import CAPTION_TEMPLATES, GraphicsError, find_browser\n"),
("from vp.script_styles import load_script_style_guide\n","from vp.script_styles import load_script_style_guide\nfrom vp.scripting.adapters import (\n    EVIDENCE,\n    PLAN,\n    SCRIPT,\n    SCRIPT_STAGE_ADAPTERS,\n    new_stage_is_on,\n)\n"),
('''RECENT_VIDEOS = 3
''','''RECENT_VIDEOS = 3
_OPENING_LOOKS = ("hook_pop", "hook_slam", "hook_band", "hook_rise")
'''),
('''        report.language = language

''','''        report.language = language
        brief_ref = _as_ref(self.store.ref_dict(brief_res.artifacts[0].artifact_id))
        # The new script stage is off unless the operator sets VP_SCRIPT_STAGE=new.
        new_script = not supplied and new_stage_is_on()

'''),
('''                format_policy[key] = brief[key]
        research_res = self._run(
''','''                format_policy[key] = brief[key]
        questions: tuple[str, ...] = ()
        stage_params: dict[str, Any] = {}
        if new_script:
            from vp.providers.ollama import chars_per_second_for

            stage_params = {
                "chars_per_second": chars_per_second_for(targets, language),
                "time_sensitive": is_time_sensitive,
            }
            plan_ref = self._run(
                C("script_plan"),
                request=BriefNormalizationRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    raw_brief_ref=brief_ref,
                    params=stage_params,
                ),
                result_type=BriefNormalizationResult,
                adapter_id=PLAN,
            ).artifacts[0]
            plan = json.loads(self.store.get_bytes(plan_ref.artifact_id).decode("utf-8"))
            questions = tuple(plan["questions"])
            stage_params["plan_artifact_id"] = plan_ref.artifact_id
        research_res = self._run(
'''),
('''                topic=str(brief.get("topic", "topic")),
                format_policy=format_policy,
            ),
            result_type=ResearchResult,
        )
        research_art = research_res.artifacts[0]
''','''                topic=str(brief.get("topic", "topic")),
                format_policy=format_policy,
                queries=questions,
            ),
            result_type=ResearchResult,
        )
        research_art = research_res.artifacts[0]
'''),
('''        script_res = _run_script(script_params)
        cap = int(script_params.get("spoken_char_cap") or 0)
        if cap and not supplied:
''','''        if new_script:
            script_res = self._run(
                C("script_stage"),
                request=ScriptWritingRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    brief_ref=brief_ref,
                    research_ref=research_art,
                    params=stage_params,
                ),
                result_type=ScriptWritingResult,
                adapter_id=SCRIPT,
            )
        else:
            script_res = _run_script(script_params)
        cap = int(script_params.get("spoken_char_cap") or 0)
        if cap and not supplied and not new_script:
'''),
('''                repair_attempt=0,
                allow_search=evidence_allows_search,
            ),
            result_type=EvidenceReviewResult,
        )
        evidence_art = evidence_res.artifacts[0]

''','''                repair_attempt=0,
                allow_search=evidence_allows_search,
            ),
            result_type=EvidenceReviewResult,
            adapter_id=EVIDENCE if new_script else None,
        )
        evidence_art = evidence_res.artifacts[0]
        if new_script:
            # The stage has repaired what it could. What fails here is a fault, not a draft.
            if risks := list(evidence_res.unresolved_risks):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"EVIDENCE_UNVERIFIED: {'; '.join(risks)}",
                    {"code": "EVIDENCE_UNVERIFIED", "unresolved_risks": risks},
                )
            brief, brief_ref = self._promise_length(job, brief, brief_ref, script_ref)

'''),
('''                        if strict_checks:
                            claim_rows = []
''','''                        # A refused sentence always stops the run; strict_checks is about length.
                        if final_unsupported:
                            claim_rows = []
'''),
('''            if not strict_checks and all(
                "unsupported" in r.lower() or "conflicting" in r.lower() for r in reasons
            ):
                _logger.warning(
                    "pipeline.strict_checks_relaxed", check="script_review", reasons=reasons
                )
                for r in reasons:
                    pipeline_relaxed_warnings.append(f"Editorial script review check: {r}")
            else:
                reasons_str = "; ".join(reasons)
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"Editorial script review rejected script before approval 1: {reasons_str}",
                    {
                        "stage": "script_review",
                        "verdict": getattr(review_res, "verdict", "reject"),
                        "reasons": reasons,
                        "script_sha256": getattr(review_res, "script_sha256", ""),
                    },
                )
''','''            reasons_str = "; ".join(reasons)
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"Editorial script review rejected script before approval 1: {reasons_str}",
                {
                    "stage": "script_review",
                    "verdict": getattr(review_res, "verdict", "reject"),
                    "reasons": reasons,
                    "script_sha256": getattr(review_res, "script_sha256", ""),
                },
            )
'''),
('''                script_ref=script_ref,
                brief_ref=_as_ref(self.store.ref_dict(brief_res.artifacts[0].artifact_id)),
                params=shot_params,
''','''                script_ref=script_ref,
                brief_ref=brief_ref,
                params=shot_params,
'''),
('''            "unresolved_risks": list(getattr(evidence_res, "unresolved_risks", ())),
        }
''','''            "unresolved_risks": list(getattr(evidence_res, "unresolved_risks", ())),
        }
        if new_script:
            approval1_bundle["title"] = script_data["title"]
            approval1_bundle["opening_text"] = script_data["opening_text"]
            approval1_bundle["asked_duration_s"] = brief["asked_duration_s"]
'''),
('''        edit_plan_ref = _as_ref(self.store.ref_dict(plan_res.artifacts[0].artifact_id))
''','''        edit_plan_ref = _as_ref(self.store.ref_dict(plan_res.artifacts[0].artifact_id))
        if opening_text := str(script_dict.get("opening_text") or ""):
            edit_plan_ref = self._with_opening_text(job, report, edit_plan_ref, opening_text)
'''),
('''        if adapter_id in {"supplied_script", "supplied_voice"} and request.params.get(
            "supplied_narration"
        ):
''','''        if adapter_id in SCRIPT_STAGE_ADAPTERS or (
            adapter_id in {"supplied_script", "supplied_voice"}
            and request.params.get("supplied_narration")
        ):
'''),
('''    def _recent_changes(self, job: Job, *, planned: bool = False)''','''    def _promise_length(
        self, job: Job, brief: dict[str, Any], brief_ref: ArtifactRef, script_ref: ArtifactRef
    ) -> tuple[dict[str, Any], ArtifactRef]:
        """Hold the rest of the job to the length the script really has, never to a longer one.

        A person sees the shorter length at approval 1, before the voice is paid. The check
        on the finished voice keeps its limits and compares with this length.
        """
        script = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        saved = json.loads(self.store.get_bytes(brief_ref.artifact_id).decode("utf-8"))
        asked = float(saved["target_duration_s"])
        length = {
            "target_duration_s": min(asked, float(script["spoken_seconds"])),
            "asked_duration_s": asked,
        }
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps({**saved, **length}, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id="script_stage",
            adapter_version="1.0.0",
            exact_params=length,
        )
        return {**brief, **length}, _as_ref(self.store.ref_dict(row.artifact_id))

    def _with_opening_text(
        self, job: Job, report: PipelineReport, edit_plan_ref: ArtifactRef, text: str
    ) -> ArtifactRef:
        """Ask the editor to show the script's checked opening text over the first picture."""
        try:
            find_browser()
        except GraphicsError as exc:
            report.warnings.append(f"The bold opening text {text!r} is left out: {exc}")
            return edit_plan_ref
        plan = json.loads(self.store.get_bytes(edit_plan_ref.artifact_id).decode("utf-8"))
        # The text itself decides the look: the same script always gives the same video.
        look = _OPENING_LOOKS[int(sha256_hex(text.encode("utf-8")), 16) % len(_OPENING_LOOKS)]
        first = plan["scenes"][0]
        first["graphics"] = [{"template": look, "text": text}, *(first.get("graphics") or [])]
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps(plan, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id="script_stage",
            adapter_version="1.0.0",
            exact_params={"opening_text": text, "template": look},
        )
        return _as_ref(self.store.ref_dict(row.artifact_id))

    def _recent_changes(self, job: Job, *, planned: bool = False)'''),
)
edit("src/vp/adapters/builtins/text_adapters.py",
('''        strict_checks = getattr(request, "strict_checks", True)
        if request.evidence_ref is not None and strict_checks:
''','''        if request.evidence_ref is not None:
'''))
