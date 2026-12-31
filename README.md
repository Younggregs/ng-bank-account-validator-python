# ng-bank-account-validator

Python 3.10+ library for offline Nigerian NUBAN checksum checks. This development
version supports check digit generation and validation. A matching checksum
cannot confirm that an account exists or identify its owner.

## Local installation

From the repository root, run `python -m pip install .` in a virtual environment.

```python
from ng_bank_account_validator import generate_check_digit, validate_checksum

assert generate_check_digit("000001457", "000011") == 9
assert validate_checksum("0000014579", "000011")
assert not validate_checksum("0000014570", "000011")
```

Use strings to preserve leading zeros. The six-digit NUBAN prefix is formed
by prepending `000` to a three-digit bank code or `9` to a five-digit OFI code.
Provider routing codes can differ from these prefixes.

Generation requires a nine-digit serial and a valid prefix. Malformed inputs
raise `TypeError`. Validation accepts a ten-digit account number and returns
`False` for malformed inputs or a mismatched digit.

## Bank records

Use `Bank` to describe a custom directory entry. Keep the directory identifier,
checksum prefix and provider codes separate. This example uses fictional data.

```python
from ng_bank_account_validator import Bank, PaymentProvider

bank = Bank(
    id=1,
    name="Example Bank",
    slug="example_bank",
    code="000001",
    nuban_code="000011",
    provider_codes={PaymentProvider.PAYSTACK: "011"},
)
assert bank.provider_codes[PaymentProvider.PAYSTACK] == "011"
assert PaymentProvider.FLUTTERWAVE not in bank.provider_codes
```

A missing provider key means the mapping is unverified. Use an explicit
`None` for confirmed lack of support. Records and their provider mappings
are read-only. Use `dataclasses.replace` to create a modified copy.

## Development

With uv installed, run the following from the project root.

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
uv build
```

## License

MIT
