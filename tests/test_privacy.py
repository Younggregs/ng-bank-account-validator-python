import asyncio
from dataclasses import asdict

import httpx
import pytest

from ng_bank_account_validator import (
    AccountData,
    AsyncNuban,
    CardBinData,
    CardBrand,
    CardType,
    Failure,
    Nuban,
    PaymentProvider,
    Success,
)
from ng_bank_account_validator import ValidationErrorCode as Code


def test_response_display_preserves_access_without_showing_personal_data() -> None:
    account = AccountData("0000014579", "Example Customer")
    card = CardBinData(
        "001234", "Bank", "NG", "Nigeria", CardBrand.VISA, CardType.DEBIT
    )
    result = Success("private message", account)
    failure = Failure("private message", Code.PROVIDER_ERROR)
    for value in (account, card, result, Success("private message", card), failure):
        for private in ("0000014579", "Example Customer", "001234", "private message"):
            assert private not in repr(value)
            assert private not in str(value)
    assert "PROVIDER_ERROR" in repr(failure)
    assert result.message == "private message"
    assert asdict(result)["data"]["account_number"] == "0000014579"


def test_oversized_query_returns_safe_failure() -> None:
    transport = httpx.MockTransport(lambda _: pytest.fail("Unexpected network call"))
    code = "0" * 70000
    with Nuban("dummy", PaymentProvider.PAYSTACK, transport=transport) as client:
        result = client.validate_account("0000014579", code)
        assert not result.status
        assert result.error_code == Code.INVALID_REQUEST_OPTIONS
        assert "0000014579" not in result.message

    async def check_async() -> None:
        async with AsyncNuban(
            "dummy", PaymentProvider.PAYSTACK, transport=transport
        ) as other:
            assert await other.validate_account("0000014579", code) == result

    asyncio.run(check_async())


@pytest.mark.parametrize("provider", list(PaymentProvider))
def test_validate_country_before_unicode_case_conversion(
    provider: PaymentProvider,
) -> None:
    # Uppercasing a single sharp S would turn a malformed country into "SS".
    data = {
        "bin": "001234",
        "card_type": "VISA",
        "brand": "VISA",
        "bank": "Example",
        "country_name": "Example",
        "country_code": "ß",
        "issuing_country": "Example ß",
        "issuer_info": "Example DEBIT",
    }
    status = True if provider is PaymentProvider.PAYSTACK else "success"
    payload = {"status": status, "message": "OK", "data": data}
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
    with Nuban("dummy", provider, transport=transport) as client:
        result = client.resolve_card_bin("001234")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE


@pytest.mark.parametrize("status", [302, 307, 308])
def test_list_redirects_are_rejected(status: int) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.paystack.co"
        return httpx.Response(status, headers={"Location": "https://example.org/"})

    with Nuban(
        "dummy", PaymentProvider.PAYSTACK, transport=httpx.MockTransport(respond)
    ) as client:
        result = client.get_banks()
        assert not result.status and result.error_code == Code.PROVIDER_ERROR


def test_invalid_cursor_fails_without_disclosing_payload() -> None:
    payload = {
        "status": True,
        "data": [
            dict(
                name="Bank",
                code="001",
                active=True,
                country="Nigeria",
                currency="NGN",
                type="nuban",
            )
        ],
        "meta": {"next": "private\ud800"},
    }
    import json

    transport = httpx.MockTransport(
        lambda _: httpx.Response(200, content=json.dumps(payload))
    )
    with Nuban("dummy", PaymentProvider.PAYSTACK, transport=transport) as client:
        result = client.get_banks(mode="live")
        assert not result.status and result.error_code == Code.INVALID_RESPONSE
        assert "private" not in result.message
