import httpx
import pytest

from ng_bank_account_validator import (
    AccountData,
    Bank,
    BankProperty,
    CardBrand,
    CardType,
    Failure,
    Nuban,
    PaymentProvider,
    Success,
)
from ng_bank_account_validator import ValidationErrorCode as Code

PAY = PaymentProvider.PAYSTACK
NUMBER = "0000014579"
ACCOUNT = {"account_name": "Example", "account_number": NUMBER}
CARD = {
    "bin": "001234",
    "bank": " Example  Bank ",
    "country_name": "Nigeria",
    "country_code": "ng",
    "brand": "Master Card",
    "card_type": " debit ",
    "linked_bank_id": 42,
}


def client_for(payload: object) -> Nuban:
    return Nuban(
        "dummy",
        PAY,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)),
    )


def test_account() -> None:
    codes: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.paystack.co"
        assert request.url.path == "/bank/resolve"
        assert request.url.params["account_number"] == NUMBER
        assert request.extensions["timeout"]["read"] == 0.5
        codes.append(request.url.params["bank_code"])
        return httpx.Response(
            200, json={"status": True, "message": "OK", "data": ACCOUNT}
        )

    kuda = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
    assert kuda is not None
    with Nuban("dummy", PAY, transport=httpx.MockTransport(handle)) as client:
        for bank in (kuda, "00Ab"):
            result = client.validate_account(NUMBER, bank, timeout_ms=500)
            assert result.status
            assert result.data == AccountData(NUMBER, "Example")
    assert codes == ["50211", "00Ab"]


def test_card() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.paystack.co/decision/bin/001234"
        assert request.extensions["timeout"]["read"] == 1
        return httpx.Response(
            200, json={"status": True, "message": " OK ", "data": CARD}
        )

    with Nuban("dummy", PAY, transport=httpx.MockTransport(handle)) as client:
        result = client.resolve_card_bin("001234", timeout_ms=1000)
        assert result.status and result.message == "OK"
        assert result.data.brand is CardBrand.MASTERCARD
        assert result.data.card_type is CardType.DEBIT
        assert result.data.bank == "Example Bank"
        assert result.data.country_code == "NG"
        assert result.data.linked_bank_id == 42


def test_unknown_card() -> None:
    data = dict(CARD, brand="other", card_type="other", linked_bank_id=True)
    with client_for({"status": True, "message": "OK", "data": data}) as client:
        result = client.resolve_card_bin("001234")
        assert isinstance(result, Success)
        assert result.data.brand is CardBrand.UNKNOWN
        assert result.data.card_type is CardType.UNKNOWN
        assert result.data.linked_bank_id is None


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        dict(ACCOUNT, account_name=" "),
        dict(ACCOUNT, account_number="0000000000"),
        dict(ACCOUNT, bank_code=11),
    ],
)
def test_invalid_account(data: object) -> None:
    with client_for({"status": True, "message": "OK", "data": data}) as client:
        result = client.validate_account(NUMBER, "011")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


@pytest.mark.parametrize(
    "patch",
    [
        {"bin": "123456"},
        {"bank": None},
        {"country_code": "N1"},
        {"country_code": "NGA"},
        {"country_code": "éé"},
        {"brand": ""},
        {"card_type": None},
    ],
)
def test_invalid_card(patch: dict[str, object]) -> None:
    with client_for(
        {"status": True, "message": "OK", "data": {**CARD, **patch}}
    ) as client:
        result = client.resolve_card_bin("001234")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": 1, "message": "OK", "data": ACCOUNT},
        {"status": "success", "message": "OK", "data": ACCOUNT},
    ],
)
def test_invalid_envelope(payload: object) -> None:
    with client_for(payload) as client:
        result = client.validate_account(NUMBER, "011")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


def test_failures() -> None:
    with client_for({"status": False, "message": "Rejected"}) as client:
        assert client.validate_account(NUMBER, "011") == Failure(
            "Rejected", Code.PROVIDER_ERROR
        )
        assert client.resolve_card_bin("001234") == Failure(
            "Rejected", Code.PROVIDER_ERROR
        )
    with Nuban(
        "dummy", PAY, transport=httpx.MockTransport(lambda _: httpx.Response(429))
    ) as client:
        result = client.resolve_card_bin("001234")
        assert not result.status and result.error_code == Code.RATE_LIMITED


def test_no_request() -> None:
    with pytest.raises(ValueError):
        Nuban("dummy", "invalid")  # type: ignore[arg-type]
    transport = httpx.MockTransport(lambda _: pytest.fail("Unexpected request"))
    bank = Bank(id=1, slug="example", name="Example", code="011")
    unsupported = Bank(
        id=2, slug="other", name="Other", code="002", provider_codes={PAY: None}
    )
    with Nuban("dummy", PAY, transport=transport) as client:
        for result, code in [
            (client.validate_account("123", "011"), Code.INVALID_ACCOUNT_NUMBER),
            (client.validate_account(NUMBER, " 011"), Code.INVALID_BANK_CODE),
            (client.validate_account(NUMBER, bank), Code.BANK_CODE_UNAVAILABLE),
            (client.validate_account(NUMBER, unsupported), Code.BANK_NOT_SUPPORTED),
            (client.resolve_card_bin("1234567"), Code.INVALID_CARD_BIN),
            (client.resolve_card_bin("123456", timeout_ms=0), Code.INVALID_TIMEOUT),
        ]:
            assert isinstance(result, Failure) and result.error_code == code
