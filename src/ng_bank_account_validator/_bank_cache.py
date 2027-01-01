"""Per-client hybrid snapshots and shared refreshes."""

import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from dataclasses import dataclass, replace
from threading import RLock
from time import monotonic
from typing import Literal

from ._bank_lists import hybrid
from ._http import RequestError, _seconds
from .bank_list import BankListSuccess, BankListWarning, EnrichedBank, ProviderBank
from .directory import BANKS
from .enums import BankRetrievalMode as Mode
from .enums import PaymentProvider
from .enums import ValidationErrorCode as Code

Rows = tuple[ProviderBank, ...]
Snapshot = BankListSuccess[Literal[Mode.HYBRID], EnrichedBank]
_RECOVERABLE = {
    Code.NETWORK_ERROR,
    Code.REQUEST_TIMEOUT,
    Code.RATE_LIMITED,
    Code.PROVIDER_UNAVAILABLE,
    Code.INVALID_RESPONSE,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class BankCacheOptions:
    """Freshness and maximum snapshot age in milliseconds."""

    ttl_ms: int = 86_400_000
    max_age_ms: int = 604_800_000

    def __post_init__(self) -> None:
        if (
            not all(type(v) is int for v in (self.ttl_ms, self.max_age_ms))
            or not 0 <= self.ttl_ms <= self.max_age_ms < 2**53
        ):
            raise ValueError(
                "Expected integer durations with 0 <= ttl_ms <= max_age_ms < 2**53"
            )


def _cached(value: Snapshot, warning: BankListWarning | None = None) -> Snapshot:
    meta = value.metadata
    warnings = meta.warnings + ((warning,) if warning else ())
    return replace(
        value,
        metadata=replace(
            meta, source="cache", is_stale=bool(warning), warnings=warnings
        ),
    )


class BankCache:
    def __init__(
        self,
        provider: PaymentProvider,
        options: BankCacheOptions | Literal[False],
        timeout_ms: int,
    ) -> None:
        if options is False:
            options = BankCacheOptions(ttl_ms=0, max_age_ms=0)
        if not isinstance(options, BankCacheOptions):
            raise TypeError("Expected BankCacheOptions or False")
        self.options = options
        self.provider = provider
        self.timeout_ms = timeout_ms
        self.lock = RLock()
        self.generation = 0
        self.saved: Snapshot | None = None
        self.saved_at = 0.0
        self.pending: frozenset[ProviderBank] | None = None
        self.futures: dict[int, Future[Snapshot]] = {}
        self.tasks: dict[int, asyncio.Task[Snapshot]] = {}
        self.waiters: dict[asyncio.Task[Snapshot], int] = {}

    def clear(self) -> None:
        with self.lock:
            self.generation += 1
            self.saved = None
            self.pending = None
            self.futures.clear()
            self.tasks.clear()

    def _key(self, timeout: int | None) -> int:
        key = self.timeout_ms if timeout is None else timeout
        try:
            _seconds(key)
        except ValueError as exc:
            raise RequestError(Code.INVALID_TIMEOUT, str(exc)) from None
        return key

    def _age(self) -> float:
        return (monotonic() - self.saved_at) * 1000

    def _fresh(self, force: bool) -> Snapshot | None:
        if (
            not force
            and self.pending is None
            and self.saved
            and self._age() < self.options.ttl_ms
        ):
            return _cached(self.saved)
        return None

    def _store(self, rows: Rows, generation: int) -> Snapshot:
        value = hybrid(self.provider, rows)
        with self.lock:
            if generation != self.generation or not self.options.max_age_ms:
                return value
            if (
                self.saved
                and self._age() <= self.options.max_age_ms
                and len(rows) * 2 <= len(self.saved.data)
            ):
                signature = frozenset(rows)
                if self.pending != signature:
                    self.pending = signature
                    return _cached(
                        self.saved,
                        BankListWarning(
                            code="INCOMPLETE_SNAPSHOT",
                            message="Large directory reduction awaiting confirmation",
                        ),
                    )
            self.pending = None
            self.saved = value
            self.saved_at = monotonic()
            return value

    def _fallback(self, error: RequestError) -> Snapshot:
        if error.code not in _RECOVERABLE:
            raise error
        with self.lock:
            if self.saved and self._age() <= self.options.max_age_ms:
                return _cached(
                    self.saved,
                    BankListWarning(
                        code="STALE_CACHE",
                        error_code=error.code,
                        message="Refresh failed; using previous snapshot",
                    ),
                )
        rows = tuple(
            ProviderBank(provider=self.provider, name=b.name, provider_code=code)
            for b in BANKS
            if not b.historical_reason and (code := b.provider_codes.get(self.provider))
        )
        value = hybrid(self.provider, rows)
        warning = BankListWarning(
            code="BUNDLED_FALLBACK",
            error_code=error.code,
            message="Refresh failed; using bundled provider mappings",
        )
        return replace(
            value,
            metadata=replace(
                value.metadata,
                source="bundled",
                synced_at=None,
                is_stale=True,
                warnings=(*value.metadata.warnings, warning),
            ),
        )

    def get(
        self, timeout: int | None, force: bool, load: Callable[[], Rows]
    ) -> Snapshot:
        key = self._key(timeout)
        with self.lock:
            if fresh := self._fresh(force):
                return fresh
            future = self.futures.get(key)
            if future is None:
                leader = Future[Snapshot]()
                self.futures[key] = leader
                self.generation += 1
                generation = self.generation
        if future is not None:
            return future.result()
        try:
            try:
                value = self._store(load(), generation)
            except RequestError as error:
                value = self._fallback(error)
            leader.set_result(value)
            return value
        except BaseException as exc:
            leader.set_exception(exc)
            raise
        finally:
            with self.lock:
                if self.futures.get(key) is leader:
                    del self.futures[key]

    async def get_async(
        self, timeout: int | None, force: bool, load: Callable[[], Awaitable[Rows]]
    ) -> Snapshot:
        key = self._key(timeout)
        if fresh := self._fresh(force):
            return fresh
        task = self.tasks.get(key)
        if task is None or task.done():
            self.generation += 1
            generation = self.generation

            async def refresh() -> Snapshot:
                try:
                    return self._store(await load(), generation)
                except RequestError as error:
                    return self._fallback(error)

            task = asyncio.create_task(refresh())
            self.tasks[key] = task
            self.waiters[task] = 0
        self.waiters[task] += 1
        try:
            return await asyncio.shield(task)
        finally:
            self.waiters[task] -= 1
            if not self.waiters[task]:
                del self.waiters[task]
                if self.tasks.get(key) is task:
                    del self.tasks[key]
                if not task.done():
                    task.cancel()
