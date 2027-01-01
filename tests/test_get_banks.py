import asyncio

import httpx
import pytest

from ng_bank_account_validator import (
    BANKS,
    AsyncNuban,
    Nuban,
    ProviderBank,
)
from ng_bank_account_validator import BankMappingStatus as Status
from ng_bank_account_validator import BankRetrievalMode as Mode
from ng_bank_account_validator import PaymentProvider as P
from ng_bank_account_validator import ValidationErrorCode as Code
from ng_bank_account_validator._bank_lists import _match
from ng_bank_account_validator._provider_names import ALIASES


def test_reviewed_provider_names() -> None:
    directory = {b.slug: b for b in BANKS}
    for provider, names in ALIASES.items():
        for name, slug in names.items():
            code = directory[slug].provider_codes[provider]
            assert code
            status, bank = _match(
                ProviderBank(name=name, provider=provider, provider_code=code)
            )
            assert status is Status.VERIFIED
            assert bank and bank.slug == slug


def test_hybrid_snapshot() -> None:
    rows = [
        dict(name="Kuda", code="090267"),
        dict(name="New Bank", code="00Ab"),
        dict(name="GTBank Plc", code="999abc"),
        dict(name="Shared", code="00C", id=1),
        dict(name="Other", code="00D", id="1"),
        dict(name="Repeat", code="00E"),
        dict(name="Repeat 2", code="00E"),
    ]

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.extensions["timeout"]["read"] == 0.5
        return httpx.Response(200, json=dict(status="success", data=rows))

    with Nuban(
        "dummy", P.FLUTTERWAVE, transport=httpx.MockTransport(respond)
    ) as client:
        result = client.get_banks(timeout_ms=500)
    assert result.status and result.mode is Mode.HYBRID
    first = result.data[0]
    assert first.name == "Kuda" and first.bank
    assert first.bank.provider_codes[P.PAYSTACK] == "50211"
    assert all(row.bank is None for row in result.data[1:])
    assert result.data[1].mapping_status is Status.UNMAPPED
    assert result.metadata.mapping_counts == {
        Status.VERIFIED: 1,
        Status.UNMAPPED: 1,
        Status.CONFLICT: 1,
        Status.AMBIGUOUS: 4,
    }
    assert result.metadata.warnings[0].code == "MAPPING_CONFLICT"
    assert result.metadata.total == len(rows)
    assert result.metadata.synced_at and result.metadata.synced_at.endswith("Z")


def test_rename_requires_review() -> None:
    row = ProviderBank(
        name="Unreviewed Name", provider=P.FLUTTERWAVE, provider_code="090267"
    )
    assert _match(row) == (Status.CONFLICT, None)


@pytest.mark.parametrize("asynchronous", [True, False])
def test_modes(asynchronous: bool) -> None:
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        data = [
            dict(
                name="Kuda Bank",
                code="50211",
                country="Nigeria",
                currency="NGN",
                type="nuban",
                active=True,
            )
        ]
        return httpx.Response(
            200, json=dict(status=True, data=data, meta={"next": None})
        )

    transport = httpx.MockTransport(respond)

    async def run() -> None:
        async with AsyncNuban("dummy", P.PAYSTACK, transport=transport) as client:
            offline = await client.get_banks(mode="offline")
            live = await client.get_banks(mode=Mode.LIVE)
            hybrid = await client.get_banks()
        assert offline.status and offline.data is BANKS
        assert live.status and live.mode is Mode.LIVE
        assert type(live.data[0]) is ProviderBank
        assert hybrid.status and hybrid.mode is Mode.HYBRID
        assert hybrid.data[0].mapping_status is Status.VERIFIED
        assert not hybrid.metadata.warnings

    if asynchronous:
        asyncio.run(run())
    else:
        with Nuban("dummy", P.PAYSTACK, transport=transport) as client:
            offline = client.get_banks(mode="offline")
            live = client.get_banks(mode="live")
            assert offline.status and offline.data is BANKS
            assert live.status and live.mode is Mode.LIVE
            assert client.get_banks().status
    assert calls == 2


def test_failures() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(401))
    with Nuban("dummy", P.PAYSTACK, transport=transport) as client:
        for result in (
            client.get_banks(mode="bad"),
            client.get_banks(mode="offline", timeout_ms=10),
        ):
            assert (
                not result.status and result.error_code is Code.INVALID_REQUEST_OPTIONS
            )
        failed = client.get_banks()
        assert not failed.status and failed.error_code is Code.AUTHENTICATION_FAILED

    async def run() -> None:
        async with AsyncNuban("dummy", P.PAYSTACK, transport=transport) as client:
            failed = await client.get_banks()
            assert not failed.status and failed.error_code is Code.AUTHENTICATION_FAILED

    asyncio.run(run())
