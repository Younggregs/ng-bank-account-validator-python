"""Flutterwave v3 account and card BIN requests."""

import re

from ._http import RequestOptions
from ._parsing import clean, invalid, parse_account, parse_card, unpack
from .responses import AccountData, CardBinData, Success

_NETWORK = re.compile(r"^(master ?card|visa|verve)\b", re.I)
_PRODUCT = re.compile(
    r"\b(debit|credit)(?: ?(?:classic|gold|platinum|standard|premium|business))?$",
    re.I,
)


def account_request(number: str, code: str, timeout_ms: int | None) -> RequestOptions:
    return RequestOptions(
        path="/v3/accounts/resolve",
        body={"account_number": number, "account_bank": code},
        timeout_ms=timeout_ms,
    )


def account(response: dict[str, object], number: str) -> Success[AccountData]:
    message, data = unpack(
        response,
        success="success",
        failure="error",
    )
    return parse_account(message, data, number)


def card_request(digits: str, timeout_ms: int | None) -> RequestOptions:
    return RequestOptions(path=f"/v3/card-bins/{digits}", timeout_ms=timeout_ms)


def card(response: dict[str, object], digits: str) -> Success[CardBinData]:
    message, data = unpack(
        response,
        success="success",
        failure="error",
    )
    country, _, code = clean(data.get("issuing_country")).rpartition(" ")
    bank = clean(data.get("issuer_info"))
    kind = clean(data.get("card_type")).upper()
    if not kind:
        raise invalid()

    # Older payloads put the network before the issuer and funding in card_type.
    if kind in ("DEBIT", "CREDIT"):
        funding, brand = kind, "UNKNOWN"
        if prefix := _NETWORK.match(bank):
            brand = prefix[1].upper().replace(" ", "")
            bank = bank[prefix.end() :].strip()
    else:
        brand, funding = kind.replace(" ", ""), "UNKNOWN"
        if suffix := _PRODUCT.search(bank):
            funding = suffix[1].upper()
            bank = bank[: suffix.start()].strip()

    return parse_card(
        message,
        data,
        digits,
        bank=bank,
        country=country,
        code=code.upper(),
        brand=brand,
        funding=funding,
    )
