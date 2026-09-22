"""Rights and authorization data model (brief §5.16).

Internal MVP: the data model and fail-closed publishing hooks come first;
the consent UI may arrive later. Synthetic/fake fixtures are the default
until owner-authorized records exist. Publishing must block if any included
component lacks commercial-use clearance.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vp.ids import new_id


class RightsKind(StrEnum):
    FACE = "face"
    VOICE = "voice"
    OWNER_MEDIA = "owner_media"
    MUSIC = "music"
    STOCK_FOOTAGE = "stock_footage"
    AI_OUTPUT = "ai_output"
    FONT = "font"
    OTHER = "other"


class ConsentStatus(StrEnum):
    GRANTED = "granted"
    DENIED = "denied"
    PENDING = "pending"
    NOT_APPLICABLE = "not_applicable"  # e.g. no identifiable people


class RightsRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rights_id: str = Field(default_factory=lambda: new_id("rgt"))
    tenant_id: str
    kind: RightsKind
    subject: str = ""  # person/asset this authorization covers
    consent: ConsentStatus = ConsentStatus.PENDING
    commercial_use_cleared: bool = False
    synthetic_fixture: bool = True  # fixtures are the default until authorized (§5.16)
    evidence_ref: str | None = None  # where the authorization document lives
    valid_until: str | None = None  # ISO date, if scoped
    meta: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    def allows_publish(self) -> bool:
        """Fail-closed hook (§5.16): publishing blocks unless cleared.
        A registry row alone never establishes legal compliance."""
        return self.commercial_use_cleared and self.consent in (
            ConsentStatus.GRANTED,
            ConsentStatus.NOT_APPLICABLE,
        )
