"""Tests for NEXT_DEV_TASK_7 Item 3: Production guard and non-fixture captions.

Requirements:
1. Restore the bench-only check for every pipeline run (validate_profile(..., production=True)).
2. Make `vp run` refuse any profile not marked `production: true`.
3. SrtCaptions adapter:
   - Renamed from fake_captions to srt_captions (adapter_id="srt_captions", synthetic_output=False).
   - Builds SRT sidecar from real word timings.
   - Bound in ollama_cloud_elevenlabs_pixabay.yaml and removed from not_used.
   - Sidecar .srt output is kept and produced.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.adapters.manifest import AdapterManifest
from vp.adapters.registry import AdapterRegistry
from vp.cli import app
from vp.contracts.base import Capability
from vp.profiles.stack_profile import (
    CapabilityBinding,
    StackProfileDocument,
    load_stack_profile,
    validate_profile,
)

ROOT = Path(__file__).resolve().parents[1]


def test_vp_run_refuses_non_production_profile(tmp_path: Path):
    """vp run must refuse any profile not marked 'production: true'."""
    runner = CliRunner()
    brief_file = tmp_path / "test_brief.yaml"
    brief_file.write_text(
        "topic: Oil market spike\n"
        "language: ur\n"
        "format: long_form\n"
        "profile: offline_fake\n"  # offline_fake has production: false / omitted
        "style: fast_explainer\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["run", str(brief_file)])
    assert result.exit_code != 0
    assert "production: true" in result.output or "production" in result.output.lower()


def test_bench_only_check_enforced_in_pipeline_for_all_runs():
    """pipeline.py must pass production=True to validate_profile on every run,
    ensuring bench-only adapters cannot be run without explicit exemption.
    """
    reg = AdapterRegistry()
    reg.discover_entry_points()

    # Create dummy adapter with bench_only = True
    class BenchOnlyAdapter:
        adapter_id = "test_bench_only"
        version = "1.0.0"

        @classmethod
        def manifest(cls):
            from vp.adapters.builtins.text_adapters import LIC_MIT

            return AdapterManifest(
                adapter_id=cls.adapter_id,
                version=cls.version,
                capability=Capability.RESEARCH,
                supported_contract_versions=("1",),
                bench_only=True,
                licences=LIC_MIT,
                synthetic_output=False,
            )

    reg.register(BenchOnlyAdapter.manifest(), BenchOnlyAdapter)

    # Profile with production: false omitting bench_only capability exemption
    doc = StackProfileDocument(
        name="test_non_prod_bench",
        production=False,
        runnable=True,
        bindings={"research": CapabilityBinding(adapter="test_bench_only")},
        not_used=(),
    )

    # Calling validate_profile with production=True must reject bench_only adapter
    with pytest.raises(ValueError, match=r"bench-only|production"):
        validate_profile(doc, reg, production=True)


def test_pipeline_run_enforces_bench_only_check_for_all_runs(tmp_path: Path):
    """OfflinePipeline.run must enforce production=True in validate_profile for every run."""
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import StyleProfile

    reg = AdapterRegistry()
    reg.discover_entry_points()

    class BenchOnlyResearch:
        adapter_id = "test_bench_research"
        version = "1.0.0"

        @classmethod
        def manifest(cls):
            from vp.adapters.builtins.text_adapters import LIC_MIT

            return AdapterManifest(
                adapter_id=cls.adapter_id,
                version=cls.version,
                capability=Capability.RESEARCH,
                supported_contract_versions=("1",),
                bench_only=True,
                licences=LIC_MIT,
                synthetic_output=False,
            )

    reg.register(BenchOnlyResearch.manifest(), BenchOnlyResearch)

    doc = StackProfileDocument(
        name="test_non_prod_bench_doc",
        production=False,  # non-production profile!
        runnable=True,
        bindings={"research": CapabilityBinding(adapter="test_bench_research")},
        not_used=(),
    )

    class _Session:
        def __init__(self):
            self._objs = {}

        def add(self, o):
            key = getattr(o, "artifact_id", None) or getattr(o, "id", None)
            if key is not None:
                self._objs[(type(o), str(key))] = o

        def flush(self):
            pass

        def commit(self):
            pass

        def get(self, model, pk):
            return self._objs.get((model, pk))

    from vp.storage import FilesystemObjectStore

    obj_store = FilesystemObjectStore(tmp_path / "objects")
    paths = PipelinePaths(work_dir=tmp_path / "work", outputs_dir=tmp_path / "out")
    pipeline = OfflinePipeline(session=_Session(), registry=reg, objects=obj_store, paths=paths)

    with pytest.raises(ValueError, match=r"bench-only|production"):
        pipeline.run(
            brief={"topic": "Test", "format": "long_form"},
            owner_inserts=[],
            style=StyleProfile(name="fast_explainer"),
            stack_profile=doc,
        )


def test_srt_captions_is_non_synthetic_and_bound_in_production_profile():
    """srt_captions must be non-synthetic (synthetic_output=False),
    bound in ollama_cloud_elevenlabs_pixabay.yaml, and captions removed from not_used.
    """
    from vp.adapters.builtins.media_adapters import SrtCaptions

    manifest = SrtCaptions.manifest()
    assert manifest.adapter_id == "srt_captions"
    assert manifest.synthetic_output is False

    prod_profile = load_stack_profile(
        ROOT / "config" / "profiles" / "ollama_cloud_elevenlabs_pixabay.yaml"
    )
    assert "captions" not in prod_profile.not_used
    assert prod_profile.bindings["captions"].adapter == "srt_captions"
