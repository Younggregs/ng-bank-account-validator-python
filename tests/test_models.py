import json
from dataclasses import FrozenInstanceError, replace

import pytest

from ng_bank_account_validator import (
    Bank,
    BankProperty,
    CardBrand,
    CardType,
    PaymentProvider,
    ValidationErrorCode,
)


def test_bank_preserves_distinct_codes() -> None:
    codes: dict[PaymentProvider, str | None] = {
        PaymentProvider.PAYSTACK: "50211",
        PaymentProvider.FLUTTERWAVE: "090267",
    }
    bank = Bank(
        id=1,
        slug="sample",
        name="Sample",
        code="000001",
        nuban_code="000011",
        old_code="011",
        aliases=("Example",),
        provider_codes=codes,
    )
    codes.clear()
    assert bank.provider_codes[PaymentProvider.PAYSTACK] == "50211"
    assert bank.provider_codes[PaymentProvider.FLUTTERWAVE] == "090267"
    assert (bank.code, bank.nuban_code, bank.old_code) == ("000001", "000011", "011")
    with pytest.raises(FrozenInstanceError):
        bank.name = "Changed"  # type: ignore[misc]
    with pytest.raises(TypeError):
        bank.provider_codes[PaymentProvider.PAYSTACK] = "123"  # type: ignore[index]
    with pytest.raises(TypeError):
        bank.aliases[0] = "Changed"  # type: ignore[index]


def test_unverified_and_unsupported_are_distinct() -> None:
    bank = Bank(id=1, slug="sample", name="Sample", code="000001")
    assert PaymentProvider.PAYSTACK not in bank.provider_codes
    unsupported = replace(bank, provider_codes={PaymentProvider.PAYSTACK: None})
    assert unsupported.provider_codes[PaymentProvider.PAYSTACK] is None
    assert unsupported != bank
    assert len({bank, unsupported}) == 2


def test_public_enum_values() -> None:
    for enum in (
        PaymentProvider,
        BankProperty,
        CardBrand,
        CardType,
        ValidationErrorCode,
    ):
        for member in enum:
            assert json.loads(json.dumps(member)) == member.name
    assert len(ValidationErrorCode) == 18
