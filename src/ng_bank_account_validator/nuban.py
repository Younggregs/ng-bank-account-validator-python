"""Offline bank directory lookups."""

from collections.abc import Sequence

from .checksum import _digits, validate_checksum
from .directory import BANKS, WEIGHTED_BANKS
from .enums import BankProperty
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
