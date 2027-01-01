"""Candidate indexes preserve collisions, including historical entries."""

from collections import defaultdict
from collections.abc import Iterable

from .enums import PaymentProvider
from .models import Bank


def _normalize(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum())


def _valid_code(code: str | None) -> bool:
    return isinstance(code, str) and code.isascii() and code.isalnum()


class BankIndex:
    def __init__(self, banks: Iterable[Bank]) -> None:
        slugs: dict[str, list[Bank]] = defaultdict(list)
        codes: dict[str, list[Bank]] = defaultdict(list)
        names: dict[str, list[Bank]] = defaultdict(list)
        mappings: dict[tuple[PaymentProvider, str], list[Bank]] = defaultdict(list)
        for bank in banks:
            slugs[bank.slug].append(bank)
            codes[bank.code].append(bank)
            for label in {_normalize(s) for s in (bank.name, bank.slug, *bank.aliases)}:
                if label:
                    names[label].append(bank)
            for provider, code in bank.provider_codes.items():
                if code is not None and _valid_code(code):
                    mappings[provider, code].append(bank)
        self._slugs = {k: tuple(v) for k, v in slugs.items()}
        self._codes = {k: tuple(v) for k, v in codes.items()}
        self._names = {k: tuple(v) for k, v in names.items()}
        self._mappings = {k: tuple(v) for k, v in mappings.items()}

    def by_slug(self, slug: str) -> tuple[Bank, ...]:
        return self._slugs.get(slug, ())

    def by_code(self, code: str) -> tuple[Bank, ...]:
        return self._codes.get(code, ())

    def by_name(self, name: str) -> tuple[Bank, ...]:
        return self._names.get(_normalize(name), ())

    def by_provider_code(
        self, provider: PaymentProvider, code: str
    ) -> tuple[Bank, ...]:
        return self._mappings.get((provider, code), ())
