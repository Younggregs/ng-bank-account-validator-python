"""Internal transports for provider adapters."""

from collections.abc import Iterator
from contextlib import contextmanager
from types import TracebackType
from typing import TypedDict

import httpx

from .enums import PaymentProvider
from .enums import ValidationErrorCode as Code


class _Payload(TypedDict, total=False):
    params: dict[str, str]
    body: dict[str, str]


class RequestOptions(_Payload):
    path: str
    timeout_ms: int | None


_ORIGINS = {
    PaymentProvider.PAYSTACK: "https://api.paystack.co",
    PaymentProvider.FLUTTERWAVE: "https://api.flutterwave.com",
}
_STATUS_CODES = {
    401: Code.AUTHENTICATION_FAILED,
    403: Code.PERMISSION_DENIED,
    408: Code.REQUEST_TIMEOUT,
    429: Code.RATE_LIMITED,
    504: Code.REQUEST_TIMEOUT,
}


class RequestError(Exception):
    """Safe error details for conversion to a failed provider result."""

    def __init__(self, code: Code, message: str) -> None:
        self.code = code
        super().__init__(message)


def _seconds(timeout_ms: int) -> float:
    if (
        isinstance(timeout_ms, bool)
        or not isinstance(timeout_ms, int)
        or not 1 <= timeout_ms <= 2_147_483_647
    ):
        raise ValueError("timeout_ms must be an integer from 1 to 2147483647")
    return timeout_ms / 1000


@contextmanager
def _network_errors() -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException:
        raise RequestError(Code.REQUEST_TIMEOUT, "Request timed out") from None
    except httpx.DecodingError:
        raise RequestError(Code.INVALID_RESPONSE, "Invalid response encoding") from None
    except httpx.RequestError:
        raise RequestError(Code.NETWORK_ERROR, "Network request failed") from None


def _decode(response: httpx.Response) -> dict[str, object]:
    status = response.status_code
    if not response.is_success:
        fallback = Code.PROVIDER_UNAVAILABLE if status >= 500 else Code.PROVIDER_ERROR
        raise RequestError(_STATUS_CODES.get(status, fallback), f"HTTP {status}")
    try:
        data = response.json()
    except (ValueError, RecursionError):
        raise RequestError(Code.INVALID_RESPONSE, "Invalid JSON response") from None
    if not isinstance(data, dict):
        raise RequestError(Code.INVALID_RESPONSE, "Expected a JSON object")
    return data


class _Provider:
    def __init__(
        self, api_key: str, provider: PaymentProvider, timeout_ms: int
    ) -> None:
        if (
            not isinstance(api_key, str)
            or not api_key
            or not all(33 <= ord(char) <= 126 for char in api_key)
        ):
            raise ValueError("API key must contain only visible ASCII characters")
        if not isinstance(provider, PaymentProvider):
            raise ValueError("Unsupported payment provider")
        self.provider = provider
        self._origin = _ORIGINS[provider]
        self._timeout = _seconds(timeout_ms)

    def _request(
        self,
        client: httpx.Client | httpx.AsyncClient,
        path: str,
        params: dict[str, str] | None,
        body: dict[str, str] | None,
        timeout_ms: int | None,
    ) -> httpx.Request:
        if not path.startswith("/") or path.startswith("//"):
            raise RequestError(Code.INVALID_REQUEST_OPTIONS, "Expected a provider path")
        try:
            timeout = self._timeout if timeout_ms is None else _seconds(timeout_ms)
        except ValueError as error:
            raise RequestError(Code.INVALID_TIMEOUT, str(error)) from None

        try:
            return client.build_request(
                "GET" if body is None else "POST",
                self._origin + path,
                params=params,
                json=body,
                timeout=timeout,
            )
        except httpx.InvalidURL:
            raise RequestError(
                Code.INVALID_REQUEST_OPTIONS, "Invalid provider request URL"
            ) from None


class HttpClient(_Provider):
    """Bind credentials to one provider and reuse its HTTP connection pool."""

    def __init__(
        self,
        api_key: str,
        provider: PaymentProvider,
        *,
        timeout_ms: int = 10_000,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(api_key, provider, timeout_ms)
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"},
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def request_json(
        self,
        path: str,
        *,
        params: dict[str, str] | None = None,
        body: dict[str, str] | None = None,
        timeout_ms: int | None = None,
    ) -> dict[str, object]:
        """Send a GET or JSON POST with a per-operation timeout in milliseconds."""

        request = self._request(self._client, path, params, body, timeout_ms)
        with _network_errors():
            response = self._client.send(request)
        return _decode(response)


class AsyncHttpClient(_Provider):
    """Bind credentials to one provider and reuse its HTTP connection pool."""

    def __init__(
        self,
        api_key: str,
        provider: PaymentProvider,
        *,
        timeout_ms: int = 10_000,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(api_key, provider, timeout_ms)
        self._client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}"},
            follow_redirects=False,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def request_json(
        self,
        path: str,
        *,
        params: dict[str, str] | None = None,
        body: dict[str, str] | None = None,
        timeout_ms: int | None = None,
    ) -> dict[str, object]:
        """Send a GET or JSON POST with a per-operation timeout in milliseconds."""

        request = self._request(self._client, path, params, body, timeout_ms)
        with _network_errors():
            response = await self._client.send(request)
        return _decode(response)
