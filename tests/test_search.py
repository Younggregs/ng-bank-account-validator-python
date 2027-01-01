from dataclasses import replace

import pytest

from ng_bank_account_validator import (
    BANKS,
    WEIGHTED_BANKS,
    Bank,
    Nuban,
    PaymentProvider,
)

A = Bank(id=1, slug="one", name="Example Bank", code="001", weight=2)
B = Bank(id=2, slug="two", name="Example", code="002", aliases=("Second",))
OLD = replace(A, historical_reason="merged", weight=100)


def test_exact_before_partial() -> None:
    banks = [A, B, OLD]
    assert Nuban.search_banks("Example", banks=banks, limit=1) == [B]
    assert Nuban.search_banks("S-e ConD", banks=banks) == [B]
    assert Nuban.search_banks("two", banks=banks) == [B]
    assert Nuban.search_banks("00", banks=banks) == []
    assert Nuban.search_banks("001", banks=banks) == [A]
    assert Nuban.search_banks(" ", banks=banks, include_historical=True) == banks
    assert Nuban.search_banks("011", banks=WEIGHTED_BANKS)[0].old_code == "011"


def test_provider_filter() -> None:
    kuda = Nuban.search_banks("Kuda MFB")[0]
    assert kuda in Nuban.search_banks("50211", provider=PaymentProvider.PAYSTACK)
    assert kuda in Nuban.search_banks("090267", provider=PaymentProvider.FLUTTERWAVE)
    assert kuda not in Nuban.search_banks("090267", provider=PaymentProvider.PAYSTACK)
    assert kuda in Nuban.search_banks("50211")
    for code in (None, "", "123-4"):
        bank = replace(A, provider_codes={PaymentProvider.PAYSTACK: code})
        assert not Nuban.search_banks(banks=[bank], provider=PaymentProvider.PAYSTACK)


def test_prefix_filter() -> None:
    bank = replace(A, nuban_code="000011")
    banks = [bank, B, replace(B, nuban_code="100011")]
    assert Nuban.search_banks(banks=banks, has_nuban_code=True) == [bank]
    assert Nuban.search_banks(banks=banks, has_nuban_code=False) == banks[1:]
    assert len(Nuban.search_banks()) == len(BANKS) - 45


@pytest.mark.parametrize("limit", [0, -1, True, 2**53, 1.5])
def test_invalid_limit(limit: int) -> None:
    assert not Nuban.search_banks(limit=limit)


def test_malformed_inputs() -> None:
    assert not Nuban.search_banks("---")
    assert not Nuban.search_banks(provider="bad")  # type: ignore[call-overload]
    assert not Nuban.search_banks(banks=[replace(A, code=" ")])
    assert not Nuban.rank_banks(None)  # type: ignore[call-overload]


def test_ranking() -> None:
    banks = [OLD, B, A]
    assert Nuban.rank_banks(banks) == [A, B, OLD]
    assert Nuban.rank_banks(banks, {"two": 2}) == [B, A, OLD]
    assert Nuban.rank_banks(banks, {"one": 0}) == [B, A, OLD]
    assert Nuban.rank_banks(banks, {"two": 2.5}) == [B, A, OLD]
    assert banks == [OLD, B, A]
    access = Nuban.search_banks("access_bank")[0]
    assert Nuban.rank_banks([B, access]) == [access, B]
    assert Nuban.rank_banks([B, replace(access, weight=0)])[0] == B


@pytest.mark.parametrize("invalid", [-1, float("nan"), float("inf"), False])
def test_invalid_override_falls_back_to_record(invalid: float) -> None:
    assert Nuban.rank_banks([B, A], {"one": invalid}) == [A, B]
