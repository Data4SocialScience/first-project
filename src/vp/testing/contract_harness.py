"""Shared contract-test harness (brief §5.4/§7).

Every adapter must pass this suite before registration in a runnable
profile; the same suite gates BENCH_ONLY registration in the harness.
Production orchestration and the evaluation harness share these contracts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import CONTRACT_SCHEMA_VERSION, ArtifactRef, BaseRequest, BaseResult
from vp.hashing import canonical_hash


@dataclass
class ContractCheck:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class ContractSuiteReport:
    adapter_id: str
    passed: bool
    checks: list[ContractCheck] = field(default_factory=list)

    def add(self, name: str, passed: bool, detail: str = "") -> None:
        self.checks.append(ContractCheck(name, passed, detail))
        self.passed = self.passed and passed


def run_contract_suite(
    manifest: AdapterManifest,
    factory: Callable[[], Any],
    request: BaseRequest,
    *,
    result_type: type[BaseResult],
) -> ContractSuiteReport:
    """Run the shared suite: manifest validity, result typing, artifact
    integrity fields, and determinism when the manifest declares a seed."""
    report = ContractSuiteReport(adapter_id=manifest.adapter_id, passed=True)

    # 1. Manifest schema and contract compatibility.
    try:
        AdapterManifest.model_validate(manifest.model_dump(mode="json"))
        report.add("manifest_schema", True)
    except ValidationError as exc:
        report.add("manifest_schema", False, str(exc))
        return report

    report.add(
        "contract_version_supported",
        manifest.supports_contract_version(CONTRACT_SCHEMA_VERSION),
        f"declares {manifest.supported_contract_versions}",
    )

    # 2. Execution round-trip with typed results.
    adapter = factory()
    try:
        raw = adapter.execute(request)
        result = result_type.model_validate(raw)
        report.add("execute_round_trip", True)
    except Exception as exc:
        report.add("execute_round_trip", False, repr(exc))
        return report

    # 3. Artifact integrity fields (sha256 present, opaque tenant-scoped keys).
    bad = [
        a.artifact_id
        for a in result.artifacts
        if not isinstance(a, ArtifactRef)
        or len(a.sha256) != 64
        or not a.object_key.startswith(a.tenant_id + "/")
        or a.sha256 in a.object_key  # raw hashes are never object names (§5.10)
    ]
    report.add("artifact_refs_valid", not bad, f"invalid: {bad}")

    # 4. Determinism when the adapter declares it honours seeds. Volatile
    # envelope fields (fresh artifact/request ids) are normalized first —
    # determinism means identical content, not identical identifiers.
    if manifest.deterministic and request.seed is not None:
        raw2 = adapter.execute(request)
        h1 = canonical_hash(_strip_volatile(result.model_dump(mode="json")))
        h2 = canonical_hash(
            _strip_volatile(result_type.model_validate(raw2).model_dump(mode="json"))
        )
        report.add("deterministic_with_seed", h1 == h2)

    return report


def _strip_volatile(data: dict[str, Any]) -> dict[str, Any]:
    data = dict(data)
    data.pop("request_id", None)
    arts = data.get("artifacts")
    if isinstance(arts, list):
        fixed: list[Any] = []
        for a in arts:
            if isinstance(a, dict):
                a = dict(a)
                a["artifact_id"] = "<artifact_id>"
                fixed.append(a)
            else:
                fixed.append(a)
        data["artifacts"] = fixed
    return data


def assert_adapter_passes(
    manifest: AdapterManifest,
    factory: Callable[[], Any],
    request: BaseRequest,
    result_type: type[BaseResult],
) -> ContractSuiteReport:
    report = run_contract_suite(manifest, factory, request, result_type=result_type)
    if not report.passed:
        failed = [c.name for c in report.checks if not c.passed]
        raise AssertionError(f"adapter {manifest.adapter_id} failed contract suite: {failed}")
    return report
