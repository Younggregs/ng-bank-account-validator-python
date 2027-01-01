import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx
import pytest

from ng_bank_account_validator import (
    AsyncNuban,
    BankCacheOptions,
    Nuban,
    PaymentProvider,
    _bank_cache,
)
from ng_bank_account_validator import ValidationErrorCode as Code

P = PaymentProvider.FLUTTERWAVE


def response(*names: str) -> httpx.Response:
    return httpx.Response(
        200, json={"status": "success", "data": [dict(name=n, code=n) for n in names]}
    )


def test_lifetime(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 0.0
    monkeypatch.setattr(_bank_cache, "monotonic", lambda: now)
    replies = iter(
        [
            response("A"),
            response("B"),
            response("C"),
            httpx.Response(429),
            httpx.Response(503),
            response("D"),
        ]
    )
    with Nuban(
        "test",
        P,
        bank_cache=BankCacheOptions(ttl_ms=1000, max_age_ms=2000),
        transport=httpx.MockTransport(lambda _: next(replies)),
    ) as client:
        first = client.get_banks()
        assert first.status
        live = client.get_banks(mode="live")
        assert live.status and live.data[0].name == "B"
        cached = client.get_banks()
        assert (
            cached.status
            and cached.data is first.data
            and cached.metadata.source == "cache"
        )
        invalid = client.get_banks(timeout_ms=0)
        assert not invalid.status and invalid.error_code is Code.INVALID_TIMEOUT
        assert not client.get_banks(mode="live", force_refresh=True).status
        forced = client.get_banks(force_refresh=True)
        assert forced.status and forced.data[0].name == "C"
        now = 1
        stale = client.get_banks()
        assert stale.status and stale.metadata.is_stale and stale.data is forced.data
        assert stale.metadata.warnings[-1].error_code is Code.RATE_LIMITED
        assert stale.metadata.synced_at == forced.metadata.synced_at
        now = 3
        fallback = client.get_banks()
        assert fallback.status and fallback.metadata.source == "bundled"
        assert fallback.metadata.synced_at is None and fallback.metadata.is_stale
        assert fallback.metadata.warnings[-1].code == "BUNDLED_FALLBACK"
        retry = client.get_banks()
        assert retry.status and retry.data[0].name == "D"


def test_reduction() -> None:
    replies = iter(
        [
            response("A", "B", "C", "D"),
            response("A", "B"),
            response("B", "A"),
            response("C"),
        ]
    )
    with Nuban(
        "test", P, transport=httpx.MockTransport(lambda _: next(replies))
    ) as client:
        assert client.get_banks().status
        pending = client.get_banks(force_refresh=True)
        assert pending.status and len(pending.data) == 4
        assert pending.metadata.warnings[-1].code == "INCOMPLETE_SNAPSHOT"
        confirmed = client.get_banks()
        assert confirmed.status and len(confirmed.data) == 2
        client.clear_bank_cache()
        cleared = client.get_banks()
        assert cleared.status and cleared.data[0].name == "C"


def test_disabled() -> None:
    with pytest.raises(ValueError):
        BankCacheOptions(ttl_ms=5, max_age_ms=4)
    with pytest.raises(TypeError):
        Nuban("test", P, bank_cache=True)  # type: ignore[arg-type]
    replies = iter([response("A"), httpx.Response(401)])
    with Nuban(
        "test",
        P,
        bank_cache=False,
        transport=httpx.MockTransport(lambda _: next(replies)),
    ) as client:
        assert client.get_banks().status
        assert not client.get_banks().status


def test_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    waiting = Event()
    started = Event()

    def handler(request: httpx.Request) -> httpx.Response:
        started.set()
        assert waiting.wait(3)
        return response("A")

    with (
        Nuban("test", P, transport=httpx.MockTransport(handler)) as client,
        ThreadPoolExecutor(2) as pool,
    ):
        first = pool.submit(client.get_banks)
        assert started.wait(3)
        shared = client._cache.futures[10000]
        original = shared.result

        def wait() -> _bank_cache.Snapshot:
            waiting.set()
            return original()

        monkeypatch.setattr(shared, "result", wait)
        second = pool.submit(client.get_banks)
        assert first.result() is second.result()


def test_async_sharing() -> None:
    async def run() -> None:
        started = asyncio.Event()
        release = asyncio.Event()
        calls = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                started.set()
                await release.wait()
                return response("A")
            return response("B")

        async with AsyncNuban(
            "test", P, transport=httpx.MockTransport(handler)
        ) as client:
            first = asyncio.create_task(client.get_banks())
            await started.wait()
            second = asyncio.create_task(client.get_banks(timeout_ms=10000))
            await asyncio.sleep(0)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            client.clear_bank_cache()
            assert (await client.get_banks()).status
            release.set()
            old = await second
            assert old.status and old.data[0].name == "A"
            cached = await client.get_banks()
            assert cached.status and cached.data[0].name == "B"
            assert calls == 2

    asyncio.run(run())


def test_async_fallback_and_cancel() -> None:
    async def run() -> None:
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def handler(request: httpx.Request) -> httpx.Response:
            if not started.is_set():
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
            return httpx.Response(503)

        async with AsyncNuban(
            "test", P, transport=httpx.MockTransport(handler)
        ) as client:
            first = asyncio.create_task(client.get_banks())
            await started.wait()
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            await asyncio.wait_for(cancelled.wait(), 1)
            fallback = await client.get_banks()
            assert fallback.status and fallback.metadata.is_stale

    asyncio.run(run())
