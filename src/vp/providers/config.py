"""Provider hosts and endpoints configuration loader (§4, NF05, Task 5 Requirement 2).

Hosts are per-provider configuration, not code.
A versioned config file maps each provider to its base URL and allowlisted hosts.
HTTPS only.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from vp.failures import FailureType, PipelineFailure


@dataclass(frozen=True)
class ProviderHostConfig:
    name: str
    base_url: str
    secret_env: str
    allowed_hosts: tuple[str, ...]
    documentation: str

    def is_host_allowed(self, host: str) -> bool:
        if not host:
            return False
        return host.lower() in self.allowed_hosts


_DEFAULT_CONFIG_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "config" / "providers.yaml"
)


def get_providers_config_path() -> Path:
    env_path = os.environ.get("VP_PROVIDERS_CONFIG")
    if env_path:
        return Path(env_path)
    return _DEFAULT_CONFIG_PATH


def load_providers_config(config_path: Path | None = None) -> dict[str, ProviderHostConfig]:
    p = config_path or get_providers_config_path()
    if not p.exists():
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"providers configuration file not found at {p}",
            {"path": str(p)},
        )

    try:
        raw_text = p.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text)
    except Exception as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"failed to parse providers configuration: {exc}",
            {"path": str(p)},
        ) from exc

    if not isinstance(data, dict) or "providers" not in data:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "providers configuration must be a dictionary with a 'providers' key",
            {"path": str(p)},
        )

    allow_loopback = os.environ.get("VP_ALLOW_LOOPBACK_MOCK") == "1"
    res: dict[str, ProviderHostConfig] = {}
    for name, item in data["providers"].items():
        if not isinstance(item, dict):
            continue
        base_url = str(item.get("base_url", "")).strip()
        parts = urlsplit(base_url)
        if not allow_loopback and parts.scheme != "https":
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"provider {name!r} base URL must use HTTPS, got {parts.scheme!r}",
                {"provider": name, "base_url": base_url},
            )

        hosts = [h.lower().strip() for h in item.get("allowed_hosts", []) if h]
        base_host = (parts.netloc.split(":")[0]).lower()
        if base_host and base_host not in hosts:
            hosts.append(base_host)

        res[name] = ProviderHostConfig(
            name=name,
            base_url=base_url,
            secret_env=str(item.get("secret_env", "")).strip(),
            allowed_hosts=tuple(hosts),
            documentation=str(item.get("documentation", "")).strip(),
        )

    return res


def get_provider_config(provider_name: str) -> ProviderHostConfig:
    configs = load_providers_config()
    if provider_name not in configs:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"unknown provider {provider_name!r}; not in config/providers.yaml",
            {"provider": provider_name, "available": list(configs.keys())},
        )
    return configs[provider_name]
