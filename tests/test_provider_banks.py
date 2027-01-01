import asyncio
from collections.abc import Callable

import httpx
import pytest

from ng_bank_account_validator import PaymentProvider as P
from ng_bank_account_validator import ProviderBank
from ng_bank_account_validator import ValidationErrorCode as Code
from ng_bank_account_validator._http import AsyncHttpClient, HttpClient, RequestError
from ng_bank_account_validator._provider_banks import fetch_banks, fetch_banks_async

ROW = dict(
    name=" New  Bank ",
    code="00Ab",
    active=True,
    country="Nigeria",
    currency="NGN",
    type="nuban",
    pay_with_bank=False,
)


def run(
    provider: P,
    handler: Callable[[httpx.Request], httpx.Response],
    asynchronous: bool = False,
) -> tuple[ProviderBank, ...]:
    transport = httpx.MockTransport(handler)

    async def fetch() -> tuple[ProviderBank, ...]:
        client = AsyncHttpClient("test", provider, transport=transport)
        try:
            return await fetch_banks_async(client, 250)
        finally:
            await client.aclose()

    if asynchronous:
        return asyncio.run(fetch())
    with HttpClient("test", provider, transport=transport) as client:
        return fetch_banks(client, 250)


@pytest.mark.parametrize("asynchronous", [True, False])
def test_paystack(asynchronous: bool) -> None:
    cursor = "a+b&next=/other"
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.method == "GET"
        assert request.headers["Authorization"] == "Bearer test"
        assert request.extensions["timeout"]["read"] == 0.25
        assert request.url.host == "api.paystack.co"
        assert request.url.path == "/bank"
        params = dict(
            country="nigeria",
            currency="NGN",
            type="nuban",
            use_cursor="true",
            perPage="100",
        )
        if calls == 2:
            params["next"] = cursor
        assert dict(request.url.params) == params
        rows = (
            [
                ROW,
                dict(ROW, active=False),
                dict(ROW, is_deleted=True),
                dict(ROW, country="Ghana"),
                dict(ROW, currency="GHS"),
                dict(ROW, type="mobile_money"),
            ]
            if calls == 1
            else [ROW, dict(ROW, id=2, name="Another")]
        )
        return httpx.Response(
            200,
            json=dict(
                status=True, data=rows, meta={"next": cursor if calls == 1 else None}
            ),
        )

    result = run(P.PAYSTACK, handler, asynchronous)
    assert calls == 2
    assert [r.name for r in result] == ["New Bank", "Another"]
    assert result[0].provider_code == "00Ab"
    assert result[0].capabilities == {"pay_with_bank": False}
    assert result[1].provider_id == 2


@pytest.mark.parametrize("asynchronous", [True, False])
def test_flutterwave(asynchronous: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert (
            str(request.url)
            == "https://api.flutterwave.com/v3/banks/NG?include_provider_type=1"
        )
        return httpx.Response(
            200,
            json=dict(
                status="success",
                data=[
                    dict(name="Kuda", code="090267", id="22", provider_type=" BANK ")
                ],
            ),
        )

    assert run(P.FLUTTERWAVE, handler, asynchronous) == (
        ProviderBank(
            name="Kuda",
            provider=P.FLUTTERWAVE,
            provider_code="090267",
            provider_id="22",
            provider_type="BANK",
        ),
    )


@pytest.mark.parametrize(
    "row",
    [
        None,
        dict(ROW, active=1),
        dict(ROW, active=False),
        dict(ROW, id=True),
        dict(ROW, id=None),
        dict(ROW, id=" "),
        dict(ROW, code=123),
        dict(ROW, pay_with_bank=1),
    ],
)
def test_bad_row_or_empty_selection(row: object) -> None:
    with pytest.raises(RequestError) as error:
        run(
            P.PAYSTACK,
            lambda _: httpx.Response(
                200, json=dict(status=True, data=[row], meta={"next": None})
            ),
        )
    assert error.value.code is Code.INVALID_RESPONSE


@pytest.mark.parametrize("meta", [None, {}, {"next": ""}, {"next": "repeat"}])
def test_invalid_pagination(meta: object) -> None:
    with pytest.raises(RequestError) as error:
        run(
            P.PAYSTACK,
            lambda _: httpx.Response(
                200, json=dict(status=True, data=[ROW], meta=meta)
            ),
        )
    assert error.value.code is Code.INVALID_RESPONSE


@pytest.mark.parametrize("data", [[], [dict(name="Bank", code="001", provider_type=2)]])
def test_invalid_flutterwave(data: object) -> None:
    with pytest.raises(RequestError) as error:
        run(
            P.FLUTTERWAVE,
            lambda _: httpx.Response(200, json=dict(status="success", data=data)),
        )
    assert error.value.code is Code.INVALID_RESPONSE


@pytest.mark.parametrize(
    "status,code", [(False, Code.PROVIDER_ERROR), (1, Code.INVALID_RESPONSE)]
)
def test_provider_status(status: object, code: Code) -> None:
    with pytest.raises(RequestError) as error:
        run(
            P.PAYSTACK,
            lambda _: httpx.Response(200, json=dict(status=status, message="private")),
        )
    assert error.value.code is code
    assert "private" not in str(error.value)


@pytest.mark.parametrize("asynchronous", [True, False])
def test_failed_second_page(asynchronous: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "next" in request.url.params:
            return httpx.Response(429)
        return httpx.Response(
            200, json=dict(status=True, data=[ROW], meta={"next": "more"})
        )

    with pytest.raises(RequestError) as error:
        run(P.PAYSTACK, handler, asynchronous)
    assert error.value.code is Code.RATE_LIMITED


def test_unbounded_cursors_stop_at_page_limit() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert calls <= 100
        return httpx.Response(
            200, json=dict(status=True, data=[ROW], meta={"next": str(calls)})
        )

    with pytest.raises(RequestError) as error:
        run(P.PAYSTACK, handler)
    assert error.value.code is Code.INVALID_RESPONSE
    assert calls == 100
