from dataclasses import replace

import pytest

from ng_bank_account_validator import WEIGHTED_BANKS, Bank, BankProperty, Nuban


def test_exact_lookup() -> None:
    first = Nuban.get_bank("000016", BankProperty.CODE)
    assert first is not None
    assert first is Nuban.get_bank("first_bank_of_nigeria", BankProperty.SLUG)
    legacy = Nuban.get_bank("011", BankProperty.OLD_CODE)
    assert legacy is not None and legacy in WEIGHTED_BANKS
    assert legacy.slug == first.slug
    assert legacy.old_code == "011" and first.old_code is None
    historical = Nuban.get_bank("000005", BankProperty.CODE)
    assert historical is not None and historical.historical_reason == "merged"


@pytest.mark.parametrize("value", ["", " ", " 000016", "011", "missing", None, 16])
def test_invalid_lookup(value: str) -> None:
    assert Nuban.get_bank(value, BankProperty.CODE) is None


def test_unknown_property() -> None:
    assert Nuban.get_bank("000016", "name") is None  # type: ignore[arg-type]


def test_candidates() -> None:
    matches = Nuban.get_possible_nuban_banks("0000014579")
    assert [bank.slug for bank in matches] == [
        "access_bank",
        "first_bank_of_nigeria",
        "united_bank_for_africa",
    ]
    assert Nuban.get_possible_nuban_banks("0000014579", matches[::-1]) == matches[::-1]
    assert Nuban.get_possible_nuban_banks("0000014579", []) == []


def test_custom_directory() -> None:
    bank = Bank(
        id=1, slug="example", name="Example", code="000001", nuban_code="950547"
    )
    records = [
        replace(bank, historical_reason="revoked"),
        replace(bank, nuban_code=None),
        replace(bank, nuban_code="050547"),
        replace(bank, id=True),
        replace(bank, id=2**53),
        replace(bank, code=" "),
        replace(bank, name=""),
        replace(bank, slug=""),
        bank,
    ]
    assert Nuban.get_possible_nuban_banks("0000214579", records) == [bank]
    assert Nuban.get_possible_nuban_banks("0000214570", records) == []


@pytest.mark.parametrize("account", ["000001457", "000001457９", None, 1234567890])
def test_invalid_account(account: str) -> None:
    assert Nuban.get_possible_nuban_banks(account) == []


def test_invalid_directory() -> None:
    assert Nuban.get_possible_nuban_banks("0000014579", None) == []  # type: ignore[call-overload]
    assert Nuban.get_possible_nuban_banks("0000014579", [None]) == []  # type: ignore[type-var]
