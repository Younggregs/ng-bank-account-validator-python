"""Replay TypeScript SDK results offline, including provider wire formats."""

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx
import pytest

from ng_bank_account_validator import (
    AsyncNuban,
    BankProperty,
    Nuban,
    PaymentProvider,
    ValidationErrorCode,
    generate_check_digit,
    validate_checksum,
)

REFERENCE = json.loads(
    (Path(__file__).parent / "fixtures/sdk.json").read_text(encoding="utf-8")
)


def test_reference_contract() -> None:
    assert REFERENCE["version"] == "2.0.0"
    assert set(REFERENCE["errors"]) == {code.value for code in ValidationErrorCode}
    assert len(REFERENCE["checksums"]) == 32
    assert len(REFERENCE["lookups"]) == 10


@pytest.mark.parametrize("case", REFERENCE["checksums"])
def test_checksums(case: dict[str, Any]) -> None:
    serial, prefix, digit = case["serial"], case["prefix"], case["digit"]
    assert generate_check_digit(serial, prefix) == digit
    number = serial + str(digit)
    assert validate_checksum(number, prefix)
    assert [bank.id for bank in Nuban.get_possible_nuban_banks(number)] == case["ids"]


@pytest.mark.parametrize("case", REFERENCE["searches"])
def test_search(case: dict[str, Any]) -> None:
    options = case["options"]
    matches = Nuban.search_banks(
        case["query"],
        provider=PaymentProvider(options["provider"])
        if "provider" in options
        else None,
        limit=options.get("limit"),
        include_historical=options.get("includeHistorical", False),
        has_nuban_code=options.get("hasNubanCode"),
    )
    assert [bank.id for bank in matches] == case["ids"]


def test_ranking() -> None:
    matches = Nuban.get_possible_nuban_banks("0000014579")
    ranked = Nuban.rank_banks(matches, REFERENCE["weights"])
    assert [bank.id for bank in ranked] == REFERENCE["ranking"]


@pytest.mark.parametrize("case", REFERENCE["lookups"])
def test_provider_contract(case: dict[str, Any]) -> None:
    provider = PaymentProvider(case["provider"])
    bank = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
    assert bank is not None
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["Authorization"] == "Bearer dummy"
        assert {
            "method": request.method,
            "url": str(request.url.copy_with(query=None)),
            "params": dict(request.url.params),
            "body": json.loads(request.content) if request.content else None,
        } == case["request"]
        return httpx.Response(case["http"], json=case["payload"])

    account = case["method"] == "account"
    with Nuban("dummy", provider, transport=httpx.MockTransport(handle)) as client:
        result = (
            client.validate_account("0000014579", bank)
            if account
            else client.resolve_card_bin("001234")
        )
    if result.status:
        assert {k: v for k, v in asdict(result.data).items() if v is not None} == case[
            "expected"
        ]
    else:
        assert result.error_code.value == case["expected"]

    async def check_async() -> None:
        async with AsyncNuban(
            "dummy", provider, transport=httpx.MockTransport(handle)
        ) as async_client:
            actual = (
                await async_client.validate_account("0000014579", bank)
                if account
                else await async_client.resolve_card_bin("001234")
            )
            assert actual == result

    asyncio.run(check_async())
    assert calls == 2
