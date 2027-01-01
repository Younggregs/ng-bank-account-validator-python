"""Retrieve complete Nigerian bank listings through the bound HTTP transport."""

from ._bank_index import _valid_code
from ._http import AsyncHttpClient, HttpClient, RequestError, RequestOptions
from ._parsing import clean, invalid
from .bank_list import ProviderBank
from .enums import PaymentProvider, ValidationErrorCode

_PAGE_SIZE = 100
_MAX_PAGES = 100


def _eligible(row: dict[str, object]) -> bool:
    active = row.get("active")
    deleted = row.get("is_deleted", False)
    country, currency, kind = (
        clean(row.get(k)) for k in ("country", "currency", "type")
    )
    if (
        not isinstance(active, bool)
        or not isinstance(deleted, bool)
        or not all((country, currency, kind))
    ):
        raise invalid()
    return (
        active
        and not deleted
        and country.lower() == "nigeria"
        and currency.upper() == "NGN"
        and kind.lower() == "nuban"
    )


def _listing(row: dict[str, object], provider: PaymentProvider) -> ProviderBank:
    name = clean(row.get("name"))
    code = clean(row.get("code"))
    if not name or not _valid_code(code):
        raise invalid()
    identifier = row.get("id")
    if "id" not in row:
        identifier = None
    elif isinstance(identifier, str):
        if not identifier.strip():
            raise invalid()
    elif (
        isinstance(identifier, bool)
        or not isinstance(identifier, int)
        or not 0 <= identifier < 2**53
    ):
        raise invalid()
    paystack = provider is PaymentProvider.PAYSTACK
    kind = row.get("type" if paystack else "provider_type")
    if kind is not None and not clean(kind):
        raise invalid()
    capabilities = {}
    if paystack:
        for key in ("pay_with_bank", "pay_with_bank_transfer"):
            value = row.get(key)
            if value is not None:
                if not isinstance(value, bool):
                    raise invalid()
                capabilities[key] = value
    return ProviderBank(
        provider=provider,
        provider_code=code,
        name=name,
        provider_id=identifier,
        provider_type=clean(kind) or None,
        capabilities=capabilities,
    )


class _Snapshot:
    """Share page validation and cursor handling across both transports."""

    def __init__(self, provider: PaymentProvider, timeout_ms: int | None) -> None:
        self.provider = provider
        self._seen: set[str] = set()
        self._banks: dict[ProviderBank, None] = {}
        if provider is PaymentProvider.PAYSTACK:
            self.request: RequestOptions = dict(
                path="/bank",
                timeout_ms=timeout_ms,
                params={
                    "country": "nigeria",
                    "currency": "NGN",
                    "type": "nuban",
                    "use_cursor": "true",
                    "perPage": str(_PAGE_SIZE),
                },
            )
        else:
            self.request = dict(
                path="/v3/banks/NG",
                timeout_ms=timeout_ms,
                params={"include_provider_type": "1"},
            )

    def accept(self, response: dict[str, object]) -> tuple[ProviderBank, ...] | None:
        paystack = self.provider is PaymentProvider.PAYSTACK
        status = response.get("status")
        rejected = status is False if paystack else status == "error"
        successful = status is True if paystack else status == "success"
        if rejected:
            raise RequestError(
                ValidationErrorCode.PROVIDER_ERROR,
                "Provider rejected bank list request",
            )
        if not successful:
            raise invalid()
        rows = response.get("data")
        limit = _PAGE_SIZE if paystack else _PAGE_SIZE * _MAX_PAGES
        if not isinstance(rows, list) or not 0 < len(rows) <= limit:
            raise invalid()
        for row in rows:
            if not isinstance(row, dict):
                raise invalid()
            if not paystack or _eligible(row):
                # Identical rows collapse, but shared codes remain ambiguous.
                self._banks[_listing(row, self.provider)] = None
        if paystack:
            meta = response.get("meta")
            if not isinstance(meta, dict) or "next" not in meta:
                raise invalid()
            cursor = meta["next"]
            if cursor is not None:
                if (
                    not isinstance(cursor, str)
                    or not cursor.strip()
                    or cursor in self._seen
                    or len(self._seen) >= _MAX_PAGES - 1
                ):
                    raise invalid()
                # JSON can contain lone surrogates that HTTPX cannot URL-encode.
                try:
                    cursor.encode("utf-8")
                except UnicodeEncodeError:
                    raise invalid() from None
                self._seen.add(cursor)
                self.request["params"]["next"] = cursor
                return None
        if not self._banks:
            raise invalid()
        return tuple(self._banks)


def fetch_banks(
    client: HttpClient, timeout_ms: int | None = None
) -> tuple[ProviderBank, ...]:
    snapshot = _Snapshot(client.provider, timeout_ms)
    while True:
        result = snapshot.accept(client.request_json(**snapshot.request))
        if result is not None:
            return result


async def fetch_banks_async(
    client: AsyncHttpClient, timeout_ms: int | None = None
) -> tuple[ProviderBank, ...]:
    snapshot = _Snapshot(client.provider, timeout_ms)
    while True:
        result = snapshot.accept(await client.request_json(**snapshot.request))
        if result is not None:
            return result
