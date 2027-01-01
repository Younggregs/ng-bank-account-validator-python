import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from ng_bank_account_validator import (
    AsyncNuban,
    EnrichedBank,
    Nuban,
    ProviderBank,
    generate_check_digit,
)
from ng_bank_account_validator import BankMappingStatus as Status
from ng_bank_account_validator import BankRetrievalMode as Mode
from ng_bank_account_validator import PaymentProvider as P
from ng_bank_account_validator import ValidationErrorCode as Code

SERIAL = "000001457"
ACCOUNT = SERIAL + str(generate_check_digit(SERIAL, "950211"))
LIVE = ProviderBank(provider=P.FLUTTERWAVE, provider_code="00Ab", name="New Bank")
UNKNOWN = EnrichedBank(
    provider=P.FLUTTERWAVE,
    provider_code="00Ab",
    name="New Bank",
    mapping_status=Status.UNMAPPED,
)


def test_select_and_route() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/banks/NG":
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": [
                        {"name": "New Bank", "code": "00Ab"},
                        {"name": "Kuda", "code": "090267"},
                    ],
                },
            )
        paystack = request.url.host == "api.paystack.co"
        if paystack:
            assert request.url.params["bank_code"] == "50211"
        else:
            assert json.loads(request.content)["account_bank"] == "090267"
        return httpx.Response(
            200,
            json={
                "status": True if paystack else "success",
                "message": "OK",
                "data": {"account_number": ACCOUNT, "account_name": "Example"},
            },
        )

    transport = httpx.MockTransport(handler)
    with Nuban("test", P.FLUTTERWAVE, transport=transport) as client:
        result = client.get_banks()
        assert result.status and result.mode is Mode.HYBRID
        rows = result.data
        other, kuda = rows
        for term in ("Kuda", "Kuda MFB", "Kuda Microfinance Bank", "090267", "50211"):
            assert Nuban.search_banks(term, banks=rows)[0] is kuda
        assert not Nuban.search_banks("50211", banks=rows, provider=P.FLUTTERWAVE)
        assert not Nuban.search_banks(banks=rows, provider=P.PAYSTACK)
        assert Nuban.search_banks(banks=rows, has_nuban_code=False) == [other]
        assert Nuban.search_banks(banks=rows, has_nuban_code=True) == [kuda]
        ranked = Nuban.rank_banks(rows, {"kuda_microfinance_bank": 10})
        assert ranked[0] is kuda
        assert Nuban.rank_banks(rows, {"kuda_microfinance_bank": 0}) == list(rows)
        matches = Nuban.get_possible_nuban_banks(ACCOUNT, ranked)
        assert matches == [kuda] and matches[0].mapping_status is Status.VERIFIED
        assert client.validate_account(ACCOUNT, matches[0]).status

    async def cross_provider() -> None:
        async with AsyncNuban("test", P.PAYSTACK, transport=transport) as paystack:
            assert (await paystack.validate_account(ACCOUNT, kuda)).status

    asyncio.run(cross_provider())


@pytest.mark.parametrize("row", [LIVE, UNKNOWN])
def test_manual_selection(row: ProviderBank) -> None:
    assert Nuban.search_banks(
        "00ab", banks=[row, row], provider=P.FLUTTERWAVE, limit=1
    ) == [row]
    assert not Nuban.get_possible_nuban_banks(ACCOUNT, [row])

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.flutterwave.com"
        assert json.loads(request.content)["account_bank"] == "00Ab"
        return httpx.Response(
            200,
            json={
                "status": "success",
                "message": "OK",
                "data": {"account_number": ACCOUNT, "account_name": "Example"},
            },
        )

    transport = httpx.MockTransport(handler)
    with Nuban("test", P.PAYSTACK, transport=transport) as client:
        result = client.validate_account(ACCOUNT, row)
        assert not result.status and result.error_code is Code.BANK_CODE_UNAVAILABLE
    with Nuban("test", P.FLUTTERWAVE, transport=transport) as client:
        assert client.validate_account(ACCOUNT, row).status


def test_unsafe_rows_fail_locally() -> None:
    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail("Unexpected provider request")

    with Nuban(
        "test", P.FLUTTERWAVE, transport=httpx.MockTransport(unexpected)
    ) as client:
        for status in (Status.CONFLICT, Status.AMBIGUOUS):
            result = client.validate_account(
                ACCOUNT, replace(UNKNOWN, mapping_status=status)
            )
            assert not result.status and result.error_code is Code.BANK_CODE_UNAVAILABLE
        invalid = client.validate_account(ACCOUNT, replace(LIVE, provider_code=" "))
        assert not invalid.status and invalid.error_code is Code.INVALID_BANK_CODE
