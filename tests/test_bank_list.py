from dataclasses import FrozenInstanceError, replace

import pytest

from ng_bank_account_validator import (
    BANKS,
    BankListMetadata,
    BankListResponse,
    BankListSuccess,
    BankListWarning,
    EnrichedBank,
    ProviderBank,
)
from ng_bank_account_validator import BankMappingStatus as Status
from ng_bank_account_validator import BankRetrievalMode as Mode
from ng_bank_account_validator import PaymentProvider as P
from ng_bank_account_validator._bank_index import BankIndex

kuda = next(bank for bank in BANKS if bank.slug == "kuda_microfinance_bank")


def test_provider_codes_are_scoped_and_preserve_leading_zeros() -> None:
    index = BankIndex(BANKS)
    assert index.by_slug(kuda.slug) == (kuda,)
    assert index.by_code("090267") == (kuda,)
    assert index.by_name("KUDA-mfb") == (kuda,)
    assert index.by_provider_code(P.PAYSTACK, "50211") == (kuda,)
    assert index.by_provider_code(P.FLUTTERWAVE, "090267") == (kuda,)
    assert kuda not in index.by_provider_code(P.PAYSTACK, "090267")
    assert not index.by_provider_code(P.FLUTTERWAVE, "90267")


def test_collisions_preserve_order_and_deduplicate_aliases() -> None:
    original = replace(kuda, aliases=("Kuda MFB", "Kuda-MFB", "!"))
    historical = replace(original, id=999, historical_reason="merged")
    index = BankIndex([original, historical])
    assert index.by_name("Kuda MFB") == (original, historical)
    assert not index.by_name("!")
    assert index.by_provider_code(P.PAYSTACK, "50211") == (original, historical)


def test_snapshot_is_immutable() -> None:
    capabilities = {"pay_with_bank": True}
    row = EnrichedBank(
        provider=P.PAYSTACK,
        provider_code="50211",
        name="Kuda",
        capabilities=capabilities,
        mapping_status=Status.VERIFIED,
        bank=kuda,
    )
    assert isinstance(row, ProviderBank)
    counts = {Status.VERIFIED: 1}
    warning = BankListWarning(code="STALE_CACHE", message="Refresh failed")
    metadata = BankListMetadata(
        source="cache",
        synced_at="2026-01-01T00:00:00Z",
        is_stale=True,
        total=1,
        mapping_counts=counts,
        warnings=(warning,),
    )
    result: BankListResponse = BankListSuccess(
        message="OK",
        provider=P.PAYSTACK,
        mode=Mode.HYBRID,
        data=(row,),
        metadata=metadata,
    )
    capabilities.clear()
    counts.clear()
    assert result.status and result.mode is Mode.HYBRID
    assert result.data[0].bank is kuda
    assert result.data[0].capabilities["pay_with_bank"]
    assert result.metadata.mapping_counts[Status.VERIFIED] == 1
    with pytest.raises(FrozenInstanceError):
        row.name = "changed"  # type: ignore[misc]


def test_only_verified_matches_carry_metadata() -> None:
    row = EnrichedBank(
        provider=P.PAYSTACK,
        provider_code="090267",
        name="Unknown",
        mapping_status=Status.UNMAPPED,
    )
    assert row.bank is None
    with pytest.raises(ValueError):
        replace(row, bank=kuda)
    with pytest.raises(ValueError):
        replace(row, mapping_status=Status.VERIFIED, bank=kuda)
    with pytest.raises(ValueError):
        replace(row, mapping_status=Status.VERIFIED)
