"""Exercise README examples against the installed package without provider access."""

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

README = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
EXAMPLES = re.findall(r"^```python\n(.*?)^```", README, re.MULTILINE | re.DOTALL)


def test_examples_present() -> None:
    assert EXAMPLES
    for name in ("lookup", "resolve_kuda", "resolve_account"):
        assert any(f"def {name}(" in example for example in EXAMPLES)


@pytest.mark.parametrize(
    "source", EXAMPLES, ids=[f"example-{i + 1}" for i in range(len(EXAMPLES))]
)
def test_readme(source: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", "dummy")
    monkeypatch.setenv("FLUTTERWAVE_SECRET_KEY", "dummy")
    number = "0000014579"

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer dummy"
        is_flutterwave = request.url.host == "api.flutterwave.com"
        if request.url.path == "/v3/banks/NG":
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": [{"name": "Kuda", "code": "090267"}],
                },
            )
        if request.url.path.endswith("/resolve"):
            if is_flutterwave:
                assert json.loads(request.content) == {
                    "account_number": number,
                    "account_bank": "090267",
                }
            else:
                assert dict(request.url.params) == {
                    "account_number": number,
                    "bank_code": "011",
                }
            data = {"account_number": number, "account_name": "Example"}
        else:
            assert request.url.path == "/decision/bin/001234"
            data = {
                "bin": "001234",
                "bank": "Example Bank",
                "brand": "Visa",
                "card_type": "debit",
                "country_name": "Nigeria",
                "country_code": "NG",
            }
        return httpx.Response(
            200,
            json={
                "status": "success" if is_flutterwave else True,
                "message": "OK",
                "data": data,
            },
        )

    def sync_send(client: httpx.Client, request: httpx.Request) -> httpx.Response:
        return respond(request)

    async def async_send(
        client: httpx.AsyncClient, request: httpx.Request
    ) -> httpx.Response:
        return respond(request)

    monkeypatch.setattr(httpx.Client, "send", sync_send)
    monkeypatch.setattr(httpx.AsyncClient, "send", async_send)
    namespace: dict[str, Any] = {}
    exec(compile(source, "README.md", "exec"), namespace)
    if "lookup" in namespace:
        assert namespace["lookup"](number, "001234") == ("Example", "Example Bank")
    if "resolve_kuda" in namespace:
        assert namespace["resolve_kuda"](number).data.account_name == "Example"
    if "resolve_account" in namespace:
        result = asyncio.run(namespace["resolve_account"](number))
        assert result.data.account_name == "Example"
    if "listings" in namespace:
        assert namespace["listings"] == [("Kuda", "090267")]
