import json

import httpx
import pytest

from ng_bank_account_validator import (
    AccountData,
    BankProperty,
    CardBrand,
    CardType,
    Failure,
    Nuban,
    PaymentProvider,
)
from ng_bank_account_validator import ValidationErrorCode as Code

FLW = PaymentProvider.FLUTTERWAVE
NUMBER = "0000014579"
CARD = {
    "bin": "001234",
    "issuing_country": "South Africa za",
    "issuer_info": "Example Bank DEBITCLASSIC",
    "card_type": "Master Card",
}


def client_for(payload: object) -> Nuban:
    return Nuban(
        "dummy",
        FLW,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)),
    )


def test_account() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.flutterwave.com/v3/accounts/resolve"
        assert request.headers["Authorization"] == "Bearer dummy"
        assert request.extensions["timeout"]["read"] == 0.25
        assert json.loads(request.content) == {
            "account_number": NUMBER,
            "account_bank": "090267",
        }
        return httpx.Response(
            200,
            json={
                "status": "success",
                "message": "OK",
                "data": {"account_number": NUMBER, "account_name": "Example"},
            },
        )

    bank = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
    assert bank
    with Nuban("dummy", FLW, transport=httpx.MockTransport(handle)) as client:
        result = client.validate_account(NUMBER, bank, timeout_ms=250)
        assert result.status and result.data == AccountData(NUMBER, "Example")


def test_card() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://api.flutterwave.com/v3/card-bins/001234"
        assert request.extensions["timeout"]["read"] == 0.75
        return httpx.Response(
            200, json={"status": "success", "message": "OK", "data": CARD}
        )

    with Nuban("dummy", FLW, transport=httpx.MockTransport(handle)) as client:
        result = client.resolve_card_bin("001234", timeout_ms=750)
        assert result.status
        assert result.data.country_name == "South Africa"
        assert result.data.country_code == "ZA"
        assert result.data.bank == "Example Bank"
        assert result.data.card_type is CardType.DEBIT
        assert result.data.brand is CardBrand.MASTERCARD


@pytest.mark.parametrize(
    ("kind", "issuer", "bank", "brand", "funding"),
    [
        (
            "credit",
            "Master Card Example",
            "Example",
            CardBrand.MASTERCARD,
            CardType.CREDIT,
        ),
        ("debit", "Example", "Example", CardBrand.UNKNOWN, CardType.DEBIT),
        ("Visa", "Example credit gold", "Example", CardBrand.VISA, CardType.CREDIT),
        (
            "other",
            "Example DEBITPLUS",
            "Example DEBITPLUS",
            CardBrand.UNKNOWN,
            CardType.UNKNOWN,
        ),
    ],
)
def test_issuer_formats(
    kind: str, issuer: str, bank: str, brand: CardBrand, funding: CardType
) -> None:
    data = dict(CARD, card_type=kind, issuer_info=issuer)
    with client_for({"status": "success", "message": "OK", "data": data}) as client:
        result = client.resolve_card_bin("001234")
        assert result.status
        assert (result.data.bank, result.data.brand, result.data.card_type) == (
            bank,
            brand,
            funding,
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"bin": "123456"},
        {"card_type": None},
        {"issuing_country": "NG"},
        {"issuer_info": "DEBIT"},
    ],
)
def test_bad_card(patch: dict[str, object]) -> None:
    with client_for(
        {"status": "success", "message": "OK", "data": {**CARD, **patch}}
    ) as client:
        result = client.resolve_card_bin("001234")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


@pytest.mark.parametrize("status", [True, "success", "unknown"])
def test_bad_account(status: object) -> None:
    with client_for(
        {
            "status": status,
            "message": "OK",
            "data": {"account_number": "1234567890", "account_name": "Example"},
        }
    ) as client:
        result = client.validate_account(NUMBER, "011")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


def test_provider_error() -> None:
    with client_for({"status": "error", "message": "Rejected"}) as client:
        expected = Failure("Rejected", Code.PROVIDER_ERROR)
        assert client.validate_account(NUMBER, "011") == expected
        assert client.resolve_card_bin("001234") == expected
