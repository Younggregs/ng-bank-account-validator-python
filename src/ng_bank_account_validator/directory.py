"""Read-only bank lists built from the bundled TypeScript SDK snapshot."""

import json
from dataclasses import replace
from importlib.resources import files

from .enums import PaymentProvider
from .models import Bank


def _load_directory() -> tuple[tuple[Bank, ...], tuple[Bank, ...]]:
    source = files(__package__).joinpath("data").joinpath("banks.json")
    banks = []
    weighted = []
    for row in json.loads(source.read_text(encoding="utf-8")):
        bank = Bank(
            id=row["id"],
            name=row["name"],
            slug=row["slug"],
            code=row["code"],
            aliases=tuple(row.get("aliases", ())),
            nuban_code=row.get("nubanCode"),
            historical_reason=row.get("historicalReason"),
            provider_codes={
                PaymentProvider(key): code
                for key, code in row.get("providerCodes", {}).items()
            },
        )
        banks.append(bank)
        if "weighted" in row:
            entry = row["weighted"]
            weighted.append(
                replace(
                    bank,
                    id=entry["id"],
                    name=entry.get("name", bank.name),
                    old_code=entry["oldCode"],
                    weight=entry["weight"],
                )
            )
    return tuple(banks), tuple(weighted)


BANKS, WEIGHTED_BANKS = _load_directory()
