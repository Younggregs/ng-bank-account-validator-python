"""Build bank responses from complete provider snapshots."""

import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from ._bank_index import BankIndex, _normalize
from ._http import RequestError
from ._provider_names import ALIASES
from .bank_list import (
    BankListMetadata,
    BankListResponse,
    BankListSuccess,
    BankListWarning,
    EnrichedBank,
    ProviderBank,
)
from .directory import BANKS, WEIGHTED_BANKS
from .enums import BankMappingStatus as Status
from .enums import BankRetrievalMode as Mode
from .enums import (
    PaymentProvider,
    ValidationErrorCode,
)
from .models import Bank


def validate_mode(mode: str, timeout_ms: int | None, force: bool) -> Mode:
    if (
        not isinstance(force, bool)
        or (force and mode != Mode.HYBRID)
        or not isinstance(mode, str)
        or mode not in tuple(Mode)
        or (mode == Mode.OFFLINE and timeout_ms is not None)
    ):
        raise RequestError(
            ValidationErrorCode.INVALID_REQUEST_OPTIONS, "Invalid bank list options"
        )
    return Mode(mode)


def offline(provider: PaymentProvider) -> BankListResponse:
    return BankListSuccess(
        provider=provider,
        mode=Mode.OFFLINE,
        message="Banks retrieved",
        data=BANKS,
        metadata=BankListMetadata(
            source="bundled", synced_at=None, is_stale=False, total=len(BANKS)
        ),
    )


def _institution(name: str) -> str:
    name = re.sub(r"micro\s*finance\s*bank|mf\s*bank", "mfb", name.lower())
    return _normalize(re.sub(r"\b(limited|ltd|plc)\b", "", name, flags=re.ASCII))


@lru_cache(maxsize=1)
def _directory() -> tuple[BankIndex, dict[str, list[Bank]]]:
    weights = {b.slug: b.weight for b in WEIGHTED_BANKS}
    banks = [
        replace(b, weight=weights[b.slug]) if b.slug in weights else b for b in BANKS
    ]
    institutions: dict[str, list[Bank]] = defaultdict(list)
    for bank in banks:
        institutions[_institution(bank.name)].append(bank)
    return BankIndex(banks), institutions


def _match(row: ProviderBank) -> tuple[Status, Bank | None]:
    index, institutions = _directory()
    codes = index.by_provider_code(row.provider, row.provider_code)
    names = set(index.by_name(row.name))
    slug = ALIASES[row.provider].get(row.name)
    if slug:
        names.update(index.by_slug(slug))
    names.update(institutions.get(_institution(row.name), ()))
    if len(names) > 1 or len(codes) > 1:
        return Status.AMBIGUOUS, None
    bank = next(iter(names), None)
    if bank and not bank.historical_reason and codes == (bank,):
        return Status.VERIFIED, bank
    if codes or (
        bank and (bank.historical_reason or row.provider in bank.provider_codes)
    ):
        return Status.CONFLICT, None
    return Status.UNMAPPED, None


def _reconcile(rows: tuple[ProviderBank, ...]) -> tuple[EnrichedBank, ...]:
    codes = Counter(r.provider_code for r in rows)
    ids = Counter(str(r.provider_id) for r in rows if r.provider_id is not None)
    result = []
    for row in rows:
        if codes[row.provider_code] > 1 or (
            row.provider_id is not None and ids[str(row.provider_id)] > 1
        ):
            status, bank = Status.AMBIGUOUS, None
        else:
            status, bank = _match(row)
        result.append(
            EnrichedBank(
                provider=row.provider,
                provider_code=row.provider_code,
                name=row.name,
                provider_id=row.provider_id,
                provider_type=row.provider_type,
                capabilities=row.capabilities,
                mapping_status=status,
                bank=bank,
            )
        )
    return tuple(result)


def _metadata(rows: tuple[ProviderBank, ...]) -> BankListMetadata:
    return BankListMetadata(
        source="provider",
        synced_at=datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        is_stale=False,
        total=len(rows),
    )


def live(provider: PaymentProvider, rows: tuple[ProviderBank, ...]) -> BankListResponse:
    return BankListSuccess(
        provider=provider,
        mode=Mode.LIVE,
        message="Banks retrieved",
        data=rows,
        metadata=_metadata(rows),
    )


def hybrid(
    provider: PaymentProvider, rows: tuple[ProviderBank, ...]
) -> BankListSuccess[Literal[Mode.HYBRID], EnrichedBank]:
    metadata = _metadata(rows)
    enriched = _reconcile(rows)
    counts = Counter(r.mapping_status for r in enriched)
    warnings: tuple[BankListWarning, ...] = ()
    if counts[Status.CONFLICT] or counts[Status.AMBIGUOUS]:
        warnings = (
            BankListWarning(
                code="MAPPING_CONFLICT",
                message="Conflicting or ambiguous listings have no SDK metadata",
            ),
        )
    return BankListSuccess(
        provider=provider,
        mode=Mode.HYBRID,
        message="Banks retrieved",
        data=enriched,
        metadata=replace(
            metadata, mapping_counts={s: counts[s] for s in Status}, warnings=warnings
        ),
    )
