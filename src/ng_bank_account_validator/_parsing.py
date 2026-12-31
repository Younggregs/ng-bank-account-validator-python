"""Shared provider response validation."""

from ._http import RequestError
from .enums import CardBrand, CardType
from .enums import ValidationErrorCode as Code
from .responses import AccountData, CardBinData, Success


def invalid() -> RequestError:
    return RequestError(Code.INVALID_RESPONSE, "Invalid provider response")


def clean(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def unpack(
    response: dict[str, object], *, success: bool | str, failure: bool | str
) -> tuple[str, dict[str, object]]:
    message = response.get("message")
    if not isinstance(message, str) or not message.strip():
        raise invalid()
    status = response.get("status")
    if type(status) is not type(success):
        raise invalid()
    if status == failure:
        raise RequestError(Code.PROVIDER_ERROR, message)
    data = response.get("data")
    if status != success or not isinstance(data, dict):
        raise invalid()
    return message, data


def parse_account(
    message: str, data: dict[str, object], number: str
) -> Success[AccountData]:
    name = data.get("account_name")
    bank_code = data.get("bank_code")
    if (
        data.get("account_number") != number
        or not isinstance(name, str)
        or not name.strip()
        or ("bank_code" in data and not isinstance(bank_code, str))
    ):
        raise invalid()
    return Success(
        message,
        AccountData(number, name, bank_code if isinstance(bank_code, str) else None),
    )


def parse_card(
    message: str,
    data: dict[str, object],
    digits: str,
    *,
    bank: str,
    country: str,
    code: str,
    brand: str,
    funding: str,
) -> Success[CardBinData]:
    if (
        data.get("bin") != digits
        or not all((bank, country, brand, funding))
        or len(code) != 2
        or not code.isascii()
        or not code.isalpha()
    ):
        raise invalid()
    linked = data.get("linked_bank_id")
    return Success(
        clean(message),
        CardBinData(
            bin=digits,
            bank=bank,
            country_code=code.upper(),
            country_name=country,
            brand=CardBrand.__members__.get(brand, CardBrand.UNKNOWN),
            card_type=CardType.__members__.get(funding, CardType.UNKNOWN),
            linked_bank_id=linked if type(linked) is int else None,
        ),
    )
