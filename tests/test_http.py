import json

import httpx
import pytest

from ng_bank_account_validator import PaymentProvider
from ng_bank_account_validator import ValidationErrorCode as Code
from ng_bank_account_validator._http import HttpClient, RequestError

PAY = PaymentProvider.PAYSTACK


def test_get_and_timeout_override() -> None:
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.paystack.co"
        assert request.url.scheme == "https"
        assert request.url.params["bank_code"] == "011"
        assert request.headers["authorization"] == "Bearer dummy"
        seen.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json={"status": True})

    with HttpClient("dummy", PAY, transport=httpx.MockTransport(handle)) as client:
        for timeout in (None, 250, None):
            result = client.request_json(
                "/bank/resolve", params={"bank_code": "011"}, timeout_ms=timeout
            )
            assert result == {"status": True}
    assert seen == [10, 0.25, 10]
    assert client._client.is_closed


def test_post() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.flutterwave.com/v3/accounts/resolve"
        assert json.loads(request.content) == {"account_bank": "090267"}
        assert request.extensions["timeout"]["connect"] == 2
        return httpx.Response(200, json={"data": {}})

    with HttpClient(
        "dummy",
        PaymentProvider.FLUTTERWAVE,
        timeout_ms=2000,
        transport=httpx.MockTransport(handle),
    ) as client:
        assert client.request_json(
            "/v3/accounts/resolve", body={"account_bank": "090267"}
        ) == {"data": {}}


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, Code.AUTHENTICATION_FAILED),
        (403, Code.PERMISSION_DENIED),
        (408, Code.REQUEST_TIMEOUT),
        (429, Code.RATE_LIMITED),
        (504, Code.REQUEST_TIMEOUT),
        (503, Code.PROVIDER_UNAVAILABLE),
        (400, Code.PROVIDER_ERROR),
        (302, Code.PROVIDER_ERROR),
    ],
)
def test_http_failure(status: int, code: Code) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.paystack.co"
        return httpx.Response(
            status, text="private", headers={"Location": "https://example.org"}
        )

    with HttpClient("dummy", PAY, transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(RequestError) as error:
            client.request_json("/path")
        assert error.value.code == code
        assert str(error.value) == f"HTTP {status}"


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (httpx.ReadTimeout, Code.REQUEST_TIMEOUT),
        (httpx.ConnectError, Code.NETWORK_ERROR),
        (httpx.DecodingError, Code.INVALID_RESPONSE),
    ],
)
def test_transport_error(failure: type[httpx.RequestError], code: Code) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        raise failure("private")

    with HttpClient("dummy", PAY, transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(RequestError) as error:
            client.request_json("/path")
        assert error.value.code == code
        assert "private" not in str(error.value)


@pytest.mark.parametrize("content", [b"invalid", b"[]", b"null", b"\xff"])
def test_invalid_json(content: bytes) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=content))
    with HttpClient("dummy", PAY, transport=transport) as client:
        with pytest.raises(RequestError) as error:
            client.request_json("/path")
        assert error.value.code == Code.INVALID_RESPONSE


@pytest.mark.parametrize("key", ["", "a b", "a\n", "é", None])
def test_bad_key(key: str) -> None:
    with pytest.raises(ValueError):
        HttpClient(key, PAY)


def test_bad_provider() -> None:
    with pytest.raises(ValueError):
        HttpClient("dummy", None)  # type: ignore[arg-type]


@pytest.mark.parametrize("timeout", [0, -1, True, 1.5, 2147483648])
def test_bad_timeout(timeout: int) -> None:
    with pytest.raises(ValueError):
        HttpClient("dummy", PAY, timeout_ms=timeout)
    transport = httpx.MockTransport(lambda _: pytest.fail("Unexpected request"))
    with HttpClient("dummy", PAY, transport=transport) as client:
        with pytest.raises(RequestError) as error:
            client.request_json("/path", timeout_ms=timeout)
        assert error.value.code == Code.INVALID_TIMEOUT


@pytest.mark.parametrize("path", ["https://example.org", "//example.org"])
def test_invalid_path(path: str) -> None:
    transport = httpx.MockTransport(lambda _: pytest.fail("Unexpected request"))
    with HttpClient("dummy", PAY, transport=transport) as client:
        with pytest.raises(RequestError) as error:
            client.request_json(path)
        assert error.value.code == Code.INVALID_REQUEST_OPTIONS
