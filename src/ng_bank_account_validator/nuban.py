"""Offline bank directory lookups."""

from collections.abc import Mapping, Sequence
from math import isfinite

from .checksum import _digits, _is_nuban_code, validate_checksum
from .directory import BANKS, WEIGHTED_BANKS
from .enums import BankProperty, PaymentProvider, ProviderCodeStatus
from .models import Bank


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


_DEFAULT_WEIGHTS = {bank.slug: bank.weight for bank in WEIGHTED_BANKS}


def _normalize(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum())


def _valid_code(code: str | None) -> bool:
    return isinstance(code, str) and code.isascii() and code.isalnum()


class Nuban:
    """Look up banks and check NUBAN compatibility without provider credentials."""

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
        return Nuban.search_banks(provider=provider, banks=banks)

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
                code = Nuban.get_provider_bank_code(bank, provider)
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
