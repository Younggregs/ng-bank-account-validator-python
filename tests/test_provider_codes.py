from dataclasses import replace

import pytest

from ng_bank_account_validator import (
    Bank,
    BankProperty,
    Nuban,
    PaymentProvider,
    ProviderCodeStatus,
)

PAY = PaymentProvider.PAYSTACK
FLW = PaymentProvider.FLUTTERWAVE
BANK = Bank(
    id=1,
    name="Sample",
    slug="sample",
    code="000016",
    old_code="011",
    nuban_code="000011",
    provider_codes={PAY: "00Ab", FLW: None},
)


def test_provider_specific_codes() -> None:
    kuda = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
    assert kuda is not None
    assert Nuban.get_provider_bank_code(kuda, PAY) == "50211"
    assert Nuban.get_provider_bank_code(kuda, FLW) == "090267"


def test_three_outcomes() -> None:
    assert Nuban.get_provider_bank_code(BANK, PAY) == "00Ab"
    assert Nuban.get_provider_bank_code(BANK, FLW) is None
    missing = replace(BANK, provider_codes={})
    result = Nuban.get_provider_bank_code(missing, PAY)
    assert result is ProviderCodeStatus.UNVERIFIED
    assert not result


@pytest.mark.parametrize("code", ["", " 011", "A-02", "０１１", 11])
def test_invalid_codes(code: str) -> None:
    bank = replace(BANK, provider_codes={PAY: code})
    assert Nuban.get_provider_bank_code(bank, PAY) is ProviderCodeStatus.UNVERIFIED
    assert not Nuban.get_provider_banks(PAY, [bank])


@pytest.mark.parametrize("provider", [None, "OTHER"])
def test_invalid_provider(provider: PaymentProvider) -> None:
    assert Nuban.get_provider_bank_code(BANK, provider) is ProviderCodeStatus.UNVERIFIED
    assert not Nuban.get_provider_banks(provider)


def test_filter_keeps_order_and_excludes_historical() -> None:
    other = replace(BANK, slug="second", id=2)
    old = replace(BANK, historical_reason="merged")
    invalid = replace(BANK, name=" ")
    assert Nuban.get_provider_bank_code(old, PAY) == "00Ab"
    assert Nuban.get_provider_bank_code(invalid, PAY) is ProviderCodeStatus.UNVERIFIED
    banks = [other, old, invalid, BANK]
    assert Nuban.get_provider_banks(PAY, banks) == [other, BANK]
    assert Nuban.get_provider_banks(FLW, banks) == []
    assert Nuban.get_provider_banks(PAY, []) == []
