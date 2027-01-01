"""Immutable bank listings shared by synchronous and asynchronous clients."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Generic, Literal, TypeVar

from .enums import (
    BankMappingStatus,
    BankRetrievalMode,
    PaymentProvider,
    ValidationErrorCode,
)
from .models import Bank
from .responses import Failure


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderBank:
    """A provider's code and ID are local to that provider."""

    provider: PaymentProvider
    provider_code: str
    name: str
    provider_id: str | int | None = None
    provider_type: str | None = None
    capabilities: Mapping[str, bool] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "capabilities", MappingProxyType(dict(self.capabilities))
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EnrichedBank(ProviderBank):
    mapping_status: BankMappingStatus
    bank: Bank | None = None

    def __post_init__(self) -> None:
        ProviderBank.__post_init__(self)
        if self.mapping_status == BankMappingStatus.VERIFIED:
            if (
                self.bank is None
                or self.bank.provider_codes.get(self.provider) != self.provider_code
            ):
                raise ValueError("Verified listings require a matching provider code")
        elif self.bank is not None:
            raise ValueError("Only verified listings can carry directory metadata")


@dataclass(frozen=True, slots=True, kw_only=True)
class BankListWarning:
    code: Literal[
        "STALE_CACHE", "BUNDLED_FALLBACK", "INCOMPLETE_SNAPSHOT", "MAPPING_CONFLICT"
    ]
    message: str = field(repr=False)
    error_code: ValidationErrorCode | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class BankListMetadata:
    source: Literal["bundled", "provider", "cache"]
    synced_at: str | None
    is_stale: bool
    total: int
    warnings: tuple[BankListWarning, ...] = ()
    mapping_counts: Mapping[BankMappingStatus, int] = field(
        default_factory=dict, hash=False
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "warnings", tuple(self.warnings))
        object.__setattr__(
            self, "mapping_counts", MappingProxyType(dict(self.mapping_counts))
        )


_Mode = TypeVar(
    "_Mode",
    Literal[BankRetrievalMode.OFFLINE],
    Literal[BankRetrievalMode.LIVE],
    Literal[BankRetrievalMode.HYBRID],
)
_Row = TypeVar("_Row", bound=Bank | ProviderBank)


@dataclass(frozen=True, slots=True, kw_only=True)
class BankListSuccess(Generic[_Mode, _Row]):
    message: str = field(repr=False)
    provider: PaymentProvider
    mode: _Mode
    data: tuple[_Row, ...] = field(repr=False)
    metadata: BankListMetadata
    status: Literal[True] = field(default=True, init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", tuple(self.data))


BankListResponse = (
    Failure
    | BankListSuccess[Literal[BankRetrievalMode.OFFLINE], Bank]
    | BankListSuccess[Literal[BankRetrievalMode.LIVE], ProviderBank]
    | BankListSuccess[Literal[BankRetrievalMode.HYBRID], EnrichedBank]
)
