"""Adapter registry (brief §5.4).

Adapters are discovered through Python entry points (group `vp.adapters`) so
third parties plug in without edits to orchestration core. The registry
rejects duplicate adapter IDs and adapters whose contracts are incompatible
with the requested version at startup. `BENCH_ONLY` adapters are tracked and
excluded from production profiles by the profile resolver.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any, Protocol

from pydantic import ValidationError

from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
from vp.failures import PipelineFailure  # noqa: F401  (re-export convenience)
from vp.ids import new_id


class Adapter(Protocol):
    """Structural interface every adapter implements."""

    manifest: AdapterManifest

    def execute(self, request: Any) -> Any: ...


@dataclass(frozen=True)
class Registration:
    adapter_id: str
    version: str
    capability: Capability
    manifest: AdapterManifest
    factory: Any  # callable -> Adapter instance
    bench_only: bool


class AdapterRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, Registration] = {}

    def register(self, manifest: AdapterManifest, factory: Any) -> Registration:
        if manifest.adapter_id in self._by_id:
            raise ValueError(f"duplicate adapter id: {manifest.adapter_id!r}")
        self._require_current_contract(manifest)
        reg = Registration(
            adapter_id=manifest.adapter_id,
            version=manifest.version,
            capability=manifest.capability,
            manifest=manifest,
            factory=factory,
            bench_only=manifest.bench_only,
        )
        self._by_id[manifest.adapter_id] = reg
        return reg

    def get(self, adapter_id: str) -> Registration:
        try:
            return self._by_id[adapter_id]
        except KeyError:
            raise KeyError(f"unknown adapter id: {adapter_id!r}") from None

    def require(self, adapter_id: str, *, capability: Capability, production: bool) -> Registration:
        reg = self.get(adapter_id)
        if reg.capability is not capability:
            raise ValueError(
                f"adapter {adapter_id!r} has capability {reg.capability!s}, expected {capability!s}"
            )
        if production and reg.bench_only:
            raise ValueError(
                f"adapter {adapter_id!r} is BENCH_ONLY and cannot run in a production profile"
            )
        return reg

    def list_all(
        self, capability: Capability | None = None, *, include_bench: bool = True
    ) -> list[Registration]:
        regs: list[Registration] = list(self._by_id.values())
        if capability is not None:
            regs = [r for r in regs if r.capability is capability]
        if not include_bench:
            regs = [r for r in regs if not r.bench_only]
        return sorted(regs, key=lambda r: r.adapter_id)

    def discover_entry_points(self) -> list[str]:
        """Load adapters advertised under the `vp.adapters` entry-point group.

        Returns the ids that registered; raises on duplicates/incompatible
        contract versions (startup rejection, brief §5.4).
        """
        registered: list[str] = []
        for ep in entry_points(group="vp.adapters"):
            factory = ep.load()
            manifest = factory.manifest()  # entry-point target: callable -> manifest
            self.register(manifest, factory)
            registered.append(manifest.adapter_id)
        return registered

    def instantiate(self, adapter_id: str) -> Any:
        reg = self.get(adapter_id)
        return reg.factory()

    @staticmethod
    def _require_current_contract(manifest: AdapterManifest) -> None:
        if not manifest.supports_contract_version(CONTRACT_SCHEMA_VERSION):
            raise ValueError(
                f"adapter {manifest.adapter_id!r} does not support contract version "
                f"{CONTRACT_SCHEMA_VERSION!s} (declares {manifest.supported_contract_versions})"
            )


def manifest_or_raise(data: dict[str, Any]) -> AdapterManifest:
    try:
        return AdapterManifest.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"invalid adapter manifest: {exc}") from exc


def fresh_request_id() -> str:
    return new_id("req")
