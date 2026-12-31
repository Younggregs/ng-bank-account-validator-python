from ._http import RequestOptions
from ._parsing import clean, parse_account, parse_card, unpack
from .responses import AccountData, CardBinData, Success


def account_request(number: str, code: str, timeout_ms: int | None) -> RequestOptions:
    return RequestOptions(
        path="/bank/resolve",
        params={"account_number": number, "bank_code": code},
        timeout_ms=timeout_ms,
    )


def account(response: dict[str, object], number: str) -> Success[AccountData]:
    message, data = unpack(
        response,
        success=True,
        failure=False,
    )
    return parse_account(message, data, number)


def card_request(digits: str, timeout_ms: int | None) -> RequestOptions:
    return RequestOptions(
        path=f"/decision/bin/{digits}",
        timeout_ms=timeout_ms,
    )


def card(response: dict[str, object], digits: str) -> Success[CardBinData]:
    message, data = unpack(
        response,
        success=True,
        failure=False,
    )
    bank = clean(data.get("bank"))
    country = clean(data.get("country_name"))
    code = clean(data.get("country_code")).upper()
    brand = clean(data.get("brand")).upper().replace(" ", "")
    funding = clean(data.get("card_type")).upper()
    return parse_card(
        message,
        data,
        digits,
        bank=bank,
        country=country,
        code=code,
        brand=brand,
        funding=funding,
    )
