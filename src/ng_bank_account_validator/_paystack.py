"""Paystack request construction and response validation."""

from ._http import HttpClient, RequestError
from .enums import CardBrand, CardType
from .enums import ValidationErrorCode as Code
from .responses import AccountData, CardBinData, Success


def _invalid() -> RequestError:
    return RequestError(Code.INVALID_RESPONSE, "Invalid Paystack response")


def _clean(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _unpack(response: dict[str, object]) -> tuple[str, dict[str, object]]:
    message = response.get("message")
    if not isinstance(message, str) or not message.strip():
        raise _invalid()
    if response.get("status") is False:
        raise RequestError(Code.PROVIDER_ERROR, message)
    data = response.get("data")
    if response.get("status") is not True or not isinstance(data, dict):
        raise _invalid()
    return message, data


def account(
    client: HttpClient, number: str, code: str, timeout_ms: int | None
) -> Success[AccountData]:
    message, data = _unpack(
        client.request_json(
            "/bank/resolve",
            params={"account_number": number, "bank_code": code},
            timeout_ms=timeout_ms,
        )
    )
    name = data.get("account_name")
    bank_code = data.get("bank_code")
    if (
        data.get("account_number") != number
        or not isinstance(name, str)
        or not name.strip()
        or ("bank_code" in data and not isinstance(bank_code, str))
    ):
        raise _invalid()
    return Success(
        message,
        AccountData(number, name, bank_code if isinstance(bank_code, str) else None),
    )


def card(
    client: HttpClient, digits: str, timeout_ms: int | None
) -> Success[CardBinData]:
    message, data = _unpack(
        client.request_json(
            f"/decision/bin/{digits}",
            timeout_ms=timeout_ms,
        )
    )
    bank = _clean(data.get("bank"))
    country = _clean(data.get("country_name"))
    code = _clean(data.get("country_code")).upper()
    brand = _clean(data.get("brand")).upper().replace(" ", "")
    funding = _clean(data.get("card_type")).upper()
    if (
        data.get("bin") != digits
        or not all((bank, country, brand, funding))
        or len(code) != 2
        or not code.isascii()
        or not code.isalpha()
    ):
        raise _invalid()
    linked = data.get("linked_bank_id")
    return Success(
        _clean(message),
        CardBinData(
            bin=digits,
            bank=bank,
            country_code=code,
            country_name=country,
            brand=CardBrand.__members__.get(brand, CardBrand.UNKNOWN),
            card_type=CardType.__members__.get(funding, CardType.UNKNOWN),
            linked_bank_id=linked if type(linked) is int else None,
        ),
    )
