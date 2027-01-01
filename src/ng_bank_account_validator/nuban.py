"""Offline directory and provider lookups."""

from collections.abc import Mapping, Sequence
from math import isfinite
from types import TracebackType
from typing import Literal

import httpx

from . import _flutterwave, _paystack
from ._bank_cache import BankCache, BankCacheOptions
from ._bank_index import _normalize, _valid_code
from ._bank_lists import live, offline, validate_mode
from ._http import AsyncHttpClient, HttpClient, RequestError
from ._provider_banks import fetch_banks, fetch_banks_async
from .bank_list import BankListResponse
from .checksum import _digits, _is_nuban_code, validate_checksum
from .directory import BANKS, WEIGHTED_BANKS
from .enums import BankProperty, PaymentProvider, ProviderCodeStatus
from .enums import ValidationErrorCode as Code
from .models import Bank
from .responses import AccountValidationResponse, CardBinResponse, Failure


def _has_bank_fields(bank: Bank) -> bool:
    return (
        isinstance(bank.id, int)
        and not isinstance(bank.id, bool)
        and abs(bank.id) < 2**53
        and all(
            isinstance(value, str) and value.strip()
            for value in (bank.name, bank.slug, bank.code)
        )
    )


_DEFAULT_CACHE = BankCacheOptions()
_DEFAULT_WEIGHTS = {bank.slug: bank.weight for bank in WEIGHTED_BANKS}


class _Lookups:
    _cache: BankCache

    def clear_bank_cache(self) -> None:
        """Forget hybrid results and detach in-progress refreshes."""
        self._cache.clear()

    def __init__(self, provider: PaymentProvider) -> None:
        if provider is PaymentProvider.FLUTTERWAVE:
            self._account_request = _flutterwave.account_request
            self._card_request = _flutterwave.card_request
            self._account = _flutterwave.account
            self._card = _flutterwave.card
        else:
            self._account_request = _paystack.account_request
            self._card_request = _paystack.card_request
            self._account = _paystack.account
            self._card = _paystack.card
        self._provider = provider

    def _resolve_code(
        self, account_number: str, bank_code: str | Bank
    ) -> str | Failure:
        if not _digits(account_number, 10):
            return Failure("Expected ten account digits", Code.INVALID_ACCOUNT_NUMBER)
        if isinstance(bank_code, Bank) and _has_bank_fields(bank_code):
            code = self.get_provider_bank_code(bank_code, self._provider)
            if code is None:
                return Failure("Bank unsupported by provider", Code.BANK_NOT_SUPPORTED)
            if code is ProviderCodeStatus.UNVERIFIED:
                return Failure("No verified bank code", Code.BANK_CODE_UNAVAILABLE)
        elif isinstance(bank_code, str) and _valid_code(bank_code):
            code = bank_code
        else:
            return Failure("Invalid provider bank code", Code.INVALID_BANK_CODE)
        return code

    @staticmethod
    def get_bank(value: str, property: BankProperty) -> Bank | None:
        """Find the first exact match, including historical records."""
        if not isinstance(value, str) or not value.strip():
            return None
        if property == BankProperty.SLUG:
            return next((bank for bank in BANKS if bank.slug == value), None)
        if property == BankProperty.CODE:
            return next((bank for bank in BANKS if bank.code == value), None)
        if property == BankProperty.OLD_CODE:
            return next(
                (bank for bank in WEIGHTED_BANKS if bank.old_code == value), None
            )
        return None

    @staticmethod
    def get_possible_nuban_banks(
        account_number: str, banks: Sequence[Bank] = BANKS
    ) -> list[Bank]:
        """Return non-historical checksum matches in input order."""
        if not _digits(account_number, 10) or not isinstance(banks, Sequence):
            return []
        return [
            bank
            for bank in banks
            if isinstance(bank, Bank)
            and bank.nuban_code is not None
            and not bank.historical_reason
            and _has_bank_fields(bank)
            and validate_checksum(account_number, bank.nuban_code)
        ]

    @staticmethod
    def get_provider_bank_code(
        bank: Bank, provider: PaymentProvider
    ) -> str | None | ProviderCodeStatus:
        """Return a mapped code, None for unsupported, or UNVERIFIED if unknown."""
        if (
            not isinstance(bank, Bank)
            or not _has_bank_fields(bank)
            or provider not in tuple(PaymentProvider)
            or provider not in bank.provider_codes
        ):
            return ProviderCodeStatus.UNVERIFIED
        code = bank.provider_codes[provider]
        if code is None or _valid_code(code):
            return code
        return ProviderCodeStatus.UNVERIFIED

    @staticmethod
    def get_provider_banks(
        provider: PaymentProvider, banks: Sequence[Bank] = BANKS
    ) -> list[Bank]:
        """Return non-historical banks with a mapped code in input order."""
        if provider is None:
            return []
        return _Lookups.search_banks(provider=provider, banks=banks)

    @staticmethod
    def search_banks(
        query: str = "",
        *,
        banks: Sequence[Bank] = BANKS,
        provider: PaymentProvider | None = None,
        include_historical: bool = False,
        has_nuban_code: bool | None = None,
        limit: int | None = None,
    ) -> list[Bank]:
        """Return exact matches first, preserving order within each group."""
        if (
            not isinstance(query, str)
            or not isinstance(banks, Sequence)
            or not isinstance(include_historical, bool)
            or (has_nuban_code is not None and not isinstance(has_nuban_code, bool))
            or (provider is not None and provider not in tuple(PaymentProvider))
            or (
                limit is not None
                and (
                    not isinstance(limit, int)
                    or isinstance(limit, bool)
                    or not 0 < limit < 2**53
                )
            )
        ):
            return []

        raw = query.strip().lower()
        term = _normalize(raw)
        if raw and not term:
            return []

        exact: list[Bank] = []
        partial: list[Bank] = []
        for bank in banks:
            if not isinstance(bank, Bank) or not _has_bank_fields(bank):
                continue
            if bank.historical_reason and not include_historical:
                continue
            if (
                has_nuban_code is not None
                and _is_nuban_code(bank.nuban_code) != has_nuban_code
            ):
                continue
            codes: Sequence[str | None]
            if provider is not None:
                code = _Lookups.get_provider_bank_code(bank, provider)
                if not isinstance(code, str):
                    continue
                codes = (code,)
            else:
                codes = (bank.code, bank.old_code, *bank.provider_codes.values())

            if not term or any(
                _valid_code(c) and c.lower() == raw for c in codes if isinstance(c, str)
            ):
                exact.append(bank)
                continue
            names = [
                _normalize(n)
                for n in (bank.name, bank.slug, *bank.aliases)
                if isinstance(n, str)
            ]
            if term in names:
                exact.append(bank)
            elif any(term in name for name in names):
                partial.append(bank)
        return (exact + partial)[:limit]

    @staticmethod
    def rank_banks(
        banks: Sequence[Bank] = BANKS,
        weights_by_slug: Mapping[str, float] | None = None,
    ) -> list[Bank]:
        """Rank by override, record or bundled weight, placing historical banks last."""
        if not isinstance(banks, Sequence):
            return []
        overrides = weights_by_slug if isinstance(weights_by_slug, Mapping) else {}

        def sort_key(bank: Bank) -> tuple[bool, float]:
            historical = bool(bank.historical_reason)
            for score in (
                overrides.get(bank.slug),
                bank.weight,
                _DEFAULT_WEIGHTS.get(bank.slug),
            ):
                if isinstance(score, bool):
                    continue
                if isinstance(score, int) and score >= 0:
                    return historical, -score
                if isinstance(score, float) and isfinite(score) and score >= 0:
                    return historical, -score
            return historical, 0

        return sorted(
            (b for b in banks if isinstance(b, Bank) and _has_bank_fields(b)),
            key=sort_key,
        )


class Nuban(_Lookups):
    """Use static methods offline or create a server-side provider client."""

    def __init__(
        self,
        api_key: str,
        provider: PaymentProvider,
        *,
        timeout_ms: int = 10_000,
        bank_cache: BankCacheOptions | Literal[False] = _DEFAULT_CACHE,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(provider)
        self._cache = BankCache(provider, bank_cache, timeout_ms)
        self._http = HttpClient(
            api_key, provider, timeout_ms=timeout_ms, transport=transport
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Nuban":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def get_banks(
        self,
        *,
        mode: str = "hybrid",
        timeout_ms: int | None = None,
        force_refresh: bool = False,
    ) -> BankListResponse:
        """List bundled, live or reconciled Nigerian banks."""
        try:
            selected = validate_mode(mode, timeout_ms, force_refresh)
            if selected == "offline":
                return offline(self._provider)
            if selected == "live":
                return live(self._provider, fetch_banks(self._http, timeout_ms))
            return self._cache.get(
                timeout_ms, force_refresh, lambda: fetch_banks(self._http, timeout_ms)
            )
        except RequestError as error:
            return Failure(str(error), error.code)

    def validate_account(
        self,
        account_number: str,
        bank_code: str | Bank,
        *,
        timeout_ms: int | None = None,
    ) -> AccountValidationResponse:
        """Resolve ten digits with a provider code or mapped bank record."""
        code = self._resolve_code(account_number, bank_code)
        if isinstance(code, Failure):
            return code
        try:
            response = self._http.request_json(
                **self._account_request(account_number, code, timeout_ms)
            )
            return self._account(response, account_number)
        except RequestError as error:
            return Failure(str(error), error.code)

    def resolve_card_bin(
        self, first_six_digits: str, *, timeout_ms: int | None = None
    ) -> CardBinResponse:
        """Resolve exactly six BIN digits."""
        if not _digits(first_six_digits, 6):
            return Failure("Expected six BIN digits", Code.INVALID_CARD_BIN)
        try:
            response = self._http.request_json(
                **self._card_request(first_six_digits, timeout_ms)
            )
            return self._card(response, first_six_digits)
        except RequestError as error:
            return Failure(str(error), error.code)


class AsyncNuban(_Lookups):
    """Use static methods offline or create a server-side provider client."""

    def __init__(
        self,
        api_key: str,
        provider: PaymentProvider,
        *,
        timeout_ms: int = 10_000,
        bank_cache: BankCacheOptions | Literal[False] = _DEFAULT_CACHE,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(provider)
        self._cache = BankCache(provider, bank_cache, timeout_ms)
        self._http = AsyncHttpClient(
            api_key, provider, timeout_ms=timeout_ms, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncNuban":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def get_banks(
        self,
        *,
        mode: str = "hybrid",
        timeout_ms: int | None = None,
        force_refresh: bool = False,
    ) -> BankListResponse:
        """List bundled, live or reconciled Nigerian banks."""
        try:
            selected = validate_mode(mode, timeout_ms, force_refresh)
            if selected == "offline":
                return offline(self._provider)
            if selected == "live":
                return live(
                    self._provider, await fetch_banks_async(self._http, timeout_ms)
                )
            return await self._cache.get_async(
                timeout_ms,
                force_refresh,
                lambda: fetch_banks_async(self._http, timeout_ms),
            )
        except RequestError as error:
            return Failure(str(error), error.code)

    async def validate_account(
        self,
        account_number: str,
        bank_code: str | Bank,
        *,
        timeout_ms: int | None = None,
    ) -> AccountValidationResponse:
        """Resolve ten digits with a provider code or mapped bank record."""
        code = self._resolve_code(account_number, bank_code)
        if isinstance(code, Failure):
            return code
        try:
            response = await self._http.request_json(
                **self._account_request(account_number, code, timeout_ms)
            )
            return self._account(response, account_number)
        except RequestError as error:
            return Failure(str(error), error.code)

    async def resolve_card_bin(
        self, first_six_digits: str, *, timeout_ms: int | None = None
    ) -> CardBinResponse:
        """Resolve exactly six BIN digits."""
        if not _digits(first_six_digits, 6):
            return Failure("Expected six BIN digits", Code.INVALID_CARD_BIN)
        try:
            response = await self._http.request_json(
                **self._card_request(first_six_digits, timeout_ms)
            )
            return self._card(response, first_six_digits)
        except RequestError as error:
            return Failure(str(error), error.code)
