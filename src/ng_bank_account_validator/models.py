"""Immutable bank directory records."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from .enums import PaymentProvider


@dataclass(frozen=True, slots=True, kw_only=True)
class Bank:
    """A directory entry with separate routing codes and checksum prefix.

    A missing provider key means unverified. An explicit None means unsupported.
    """

    id: int
    slug: str
    name: str
    code: str
    aliases: tuple[str, ...] = ()
    provider_codes: Mapping[PaymentProvider, str | None] = field(
        default_factory=dict, hash=False
    )
    historical_reason: Literal["merged", "revoked"] | None = None
    nuban_code: str | None = None
    old_code: str | None = None
    weight: float | None = None

    def __post_init__(self) -> None:
        # Snapshot caller-owned containers before exposing a read-only view.
        object.__setattr__(self, "aliases", tuple(self.aliases))
        object.__setattr__(
            self, "provider_codes", MappingProxyType(dict(self.provider_codes))
        )
