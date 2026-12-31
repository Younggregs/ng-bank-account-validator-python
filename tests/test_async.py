import asyncio
import json

import httpx
import pytest

from ng_bank_account_validator import (
    AsyncNuban,
    BankProperty,
    PaymentProvider,
)
from ng_bank_account_validator import ValidationErrorCode as Code


@pytest.mark.parametrize("provider", list(PaymentProvider))
def test_concurrent_lookups(provider: PaymentProvider) -> None:
    async def run() -> None:
        started = asyncio.Event()
        flw = provider is PaymentProvider.FLUTTERWAVE

        async def handle(request: httpx.Request) -> httpx.Response:
            assert request.url.host == (
                "api.flutterwave.com" if flw else "api.paystack.co"
            )
            assert request.headers["authorization"] == "Bearer dummy"
            data: dict[str, str]
            if request.url.path.endswith("/resolve"):
                assert request.extensions["timeout"]["read"] == 0.25
                if flw:
                    assert json.loads(request.content)["account_bank"] == "090267"
                else:
                    assert request.url.params["bank_code"] == "50211"
                await asyncio.wait_for(started.wait(), timeout=2)
                data = {"account_number": "0000014579", "account_name": "Example"}
            else:
                started.set()
                assert request.url.path.endswith("/001234")
                assert request.extensions["timeout"]["read"] == 5
                data = (
                    {
                        "bin": "001234",
                        "issuer_info": "Example DEBIT",
                        "issuing_country": "Nigeria NG",
                        "card_type": "Visa",
                    }
                    if flw
                    else {
                        "bin": "001234",
                        "bank": "Example",
                        "country_code": "NG",
                        "country_name": "Nigeria",
                        "card_type": "debit",
                        "brand": "visa",
                    }
                )
            return httpx.Response(
                200,
                json={
                    "status": "success" if flw else True,
                    "message": "OK",
                    "data": data,
                },
            )

        async with AsyncNuban(
            "dummy", provider, timeout_ms=5000, transport=httpx.MockTransport(handle)
        ) as client:
            bank = client.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
            assert bank is not None
            account, card = await asyncio.gather(
                client.validate_account("0000014579", bank, timeout_ms=250),
                client.resolve_card_bin("001234"),
            )
            assert account.status and account.data.account_name == "Example"
            assert card.status and card.data.bank == "Example"
        assert client._http._client.is_closed

    asyncio.run(run())


def test_async_failures() -> None:
    async def run() -> None:
        calls = 0

        async def handle(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if request.url.path.endswith("/resolve"):
                raise httpx.ReadTimeout("private")
            return httpx.Response(429)

        async with AsyncNuban(
            "dummy", PaymentProvider.PAYSTACK, transport=httpx.MockTransport(handle)
        ) as client:
            for result, expected in [
                (
                    await client.validate_account("123", "011"),
                    Code.INVALID_ACCOUNT_NUMBER,
                ),
                (await client.resolve_card_bin("123"), Code.INVALID_CARD_BIN),
                (
                    await client.resolve_card_bin("001234", timeout_ms=0),
                    Code.INVALID_TIMEOUT,
                ),
                (
                    await client.validate_account("0000014579", "011"),
                    Code.REQUEST_TIMEOUT,
                ),
                (await client.resolve_card_bin("001234"), Code.RATE_LIMITED),
            ]:
                assert not result.status and result.error_code == expected
            assert calls == 2

    asyncio.run(run())


def test_cancellation_propagates() -> None:
    async def run() -> None:
        started = asyncio.Event()

        async def handle(request: httpx.Request) -> httpx.Response:
            started.set()
            await asyncio.Event().wait()
            raise AssertionError("Expected cancellation")

        async with AsyncNuban(
            "dummy", PaymentProvider.PAYSTACK, transport=httpx.MockTransport(handle)
        ) as client:
            task = asyncio.create_task(client.resolve_card_bin("001234"))
            await asyncio.wait_for(started.wait(), timeout=2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
