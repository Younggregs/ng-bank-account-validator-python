# ng-bank-account-validator

Python 3.10+ library for offline Nigerian bank searches, NUBAN checksums and
Paystack and Flutterwave account and card BIN lookups. A matching checksum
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

## Paystack and Flutterwave lookups

Keep your provider secret key on the server. Pass a mapped bank record or
an explicit provider code as a string. Account resolution checks the input
format and asks the selected provider to resolve it. For an offline checksum check use
`validate_checksum` separately.

```python
import os

from ng_bank_account_validator import Nuban, PaymentProvider


def lookup(account_number: str, bin_digits: str):
    with Nuban(os.environ["PAYSTACK_SECRET_KEY"], PaymentProvider.PAYSTACK) as client:
        account = client.validate_account(account_number, "011", timeout_ms=5000)
        if not account.status:
            raise RuntimeError(account.error_code.value)
        card = client.resolve_card_bin(bin_digits)
        if not card.status:
            raise RuntimeError(card.error_code.value)
        return account.data.account_name, card.data.bank
```

For Flutterwave v3, use its secret key and provider enum. Passing a bank
record selects the matching provider code automatically.

```python
import os

from ng_bank_account_validator import BankProperty, Nuban, PaymentProvider


def resolve_kuda(account_number: str):
    bank = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
    if bank is None:
        raise LookupError("Missing Kuda directory record")
    key = os.environ["FLUTTERWAVE_SECRET_KEY"]
    with Nuban(key, PaymentProvider.FLUTTERWAVE) as client:
        return client.validate_account(account_number, bank)
```

Both providers expose the same result types. Unrecognized card brands and
funding types map to `CardBrand.UNKNOWN` and `CardType.UNKNOWN`.

Pass exactly ten account digits and only the first six card digits as strings.
Both methods return a typed success or failure. Check `status` before accessing
`data` or `error_code`. Use the context manager above or call `close()` when done.
The default timeout is ten seconds per HTTP operation.

## Asynchronous lookups

Use `AsyncNuban` with Paystack or Flutterwave inside an async application.
The lookup methods return the same typed results as the synchronous client.

```python
import os

from ng_bank_account_validator import AsyncNuban, PaymentProvider


async def resolve_account(account_number: str):
    key = os.environ["PAYSTACK_SECRET_KEY"]
    async with AsyncNuban(key, PaymentProvider.PAYSTACK) as client:
        return await client.validate_account(account_number, "011", timeout_ms=5000)
```

Use `await client.resolve_card_bin(bin_digits)` for card lookups. Concurrent
tasks on the same event loop can share a client. In a web application, create
one client per provider and credential at startup and call `await client.aclose()`
at shutdown. Task cancellation propagates to the caller. Offline methods
remain synchronous.

## Offline directory

The package includes 554 entries and a 31-bank weighted subset from the
[TypeScript v2.0.0 directory audit](https://github.com/Younggregs/ng-bank-account-validator/blob/6252ce4/BANKS.md).
Both lists are immutable tuples. Match records by slug because IDs and
display names can differ between lists.

```python
from ng_bank_account_validator import BANKS, WEIGHTED_BANKS, PaymentProvider

kuda = next(bank for bank in BANKS if bank.slug == "kuda_microfinance_bank")
assert kuda.provider_codes[PaymentProvider.PAYSTACK] == "50211"
assert kuda.provider_codes[PaymentProvider.FLUTTERWAVE] == "090267"
```

The snapshot includes historical institutions. Check `historical_reason`
and verify current availability with the provider before routing payments.
Only 32 records have documented checksum prefixes.

## Find a bank or match an account number

```python
from ng_bank_account_validator import WEIGHTED_BANKS, BankProperty, Nuban

first = Nuban.get_bank("000016", BankProperty.CODE)
assert first is not None and first.slug == "first_bank_of_nigeria"

matches = Nuban.get_possible_nuban_banks("0000014579")
assert first in matches
shortlist = Nuban.get_possible_nuban_banks("0000014579", WEIGHTED_BANKS)
```

Use `BankProperty.SLUG` or `CODE` for exact directory lookups, including
historical records. `OLD_CODE` searches only the weighted list. A missing
record returns `None`.

Checksum matching preserves the order of the supplied bank sequence and
skips historical records and banks without a valid checksum prefix.
Malformed account numbers return an empty list. Multiple banks can match
the same number, so ask the user to confirm the bank.

## Resolve provider codes offline

```python
from ng_bank_account_validator import BankProperty, Nuban, PaymentProvider

kuda = Nuban.get_bank("kuda_microfinance_bank", BankProperty.SLUG)
assert kuda is not None
assert Nuban.get_provider_bank_code(kuda, PaymentProvider.PAYSTACK) == "50211"
assert Nuban.get_provider_bank_code(kuda, PaymentProvider.FLUTTERWAVE) == "090267"

choices = Nuban.get_provider_banks(PaymentProvider.PAYSTACK)
assert kuda in choices
```

Only a string result is a usable provider code. The lookup preserves case and
leading zeros. It returns `None` for an explicitly unsupported bank and
`ProviderCodeStatus.UNVERIFIED` for a missing or malformed mapping. Both
evaluate to false. The lookup never substitutes a directory code, legacy code
or NUBAN prefix.

Direct lookups can retrieve historical mappings. For a picker, use
`get_provider_banks(provider, banks)` to exclude historical and unmapped
entries while preserving input order. Omit `banks` to use the full snapshot.

## Search and rank banks

```python
from ng_bank_account_validator import Nuban, PaymentProvider

matches = Nuban.search_banks("GT Bank", provider=PaymentProvider.PAYSTACK, limit=5)
with_prefixes = Nuban.search_banks(has_nuban_code=True)
ranked = Nuban.rank_banks(with_prefixes, weights_by_slug={"first_bank_of_nigeria": 12})
assert ranked[0].slug == "first_bank_of_nigeria"
```

Search ignores case, spacing and punctuation in names, slugs and aliases.
Codes require an exact match ignoring case. A provider filter restricts results
to mapped banks and code matches to that provider. Exact results precede
partial names. Omit the query to filter only, or pass a custom sequence with
`banks=`. Historical records are hidden unless `include_historical=True`.

Ranking returns a new list with higher weights first and historical records
last. Ties keep their input order. A valid slug override takes priority over
the record weight, then the bundled shortlist weight. Missing weights default
to zero. Use finite nonnegative weights, including zero to reset a preference.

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

## Protecting lookup data

Keep API keys in server-side configuration. Never log client objects, request
headers, complete URLs, bodies or provider responses. Paystack account numbers
appear in the query string, Flutterwave account numbers appear in the POST
body and BINs appear in URL paths. Review HTTPX logging and tracing settings
before enabling request logs.

Default result displays omit provider messages and success payloads. Account
names, account numbers and BINs are also hidden in the corresponding data
objects' default representations. This does not redact direct field access,
`dataclasses.asdict()` or other serialization. Log the provider and
`error_code` for failures. Treat provider messages as untrusted text and
return only the fields your caller needs.

## Provider transport for contributors

Each HTTPX client binds its key to its provider's HTTPS
host and disables redirects. Its default timeout is 10,000 milliseconds per
operation (connect, read, write or pool wait). A request may take longer
overall. A per-call override applies only to that request.

Use mock transports and synthetic data for tests.

## Development

With uv installed, run the following from the project root.

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest
uv build
uv run python scripts/check_package.py
```

### Continuous integration

GitHub Actions tests the installed wheel on Python 3.10 through 3.15.
Each job builds a wheel from the source archive, verifies both file lists
and compares packaged modules and bank data with the checkout. The checker
expects a single release in `dist/` and uses Git to identify tracked files.
Move older builds elsewhere before checking a new version.

The suite measures branch coverage and enforces a 95% combined threshold.
Each job posts a coverage table to its summary. Download the Python version's
coverage artifact within seven days and open `index.html` for line-level details.
Python 3.12 also runs Ruff and strict mypy.

### Directory updates

To refresh the snapshot from a trusted, built TypeScript checkout, run
`node scripts/export-directory.mjs ../ng-bank-account-validator` with Node.js 22+
and review the JSON diff and test counts. Python users need no Node.js installation.

## Cross-language compatibility

The pytest suite replays offline examples from the published TypeScript SDK
2.0.0. It checks error codes, checksum candidates, searches, ranking and
mocked Paystack and Flutterwave requests. Both Python clients must agree on
the same typed results. Provider failure messages can vary, so the fixtures
compare error codes. Optional fields absent in JavaScript map to Python `None`.

To regenerate the fixtures from the repository root with Node.js 22 or newer,
run the following commands and review the diff before committing.

```sh
ref=$(mktemp -d)
npm install --prefix "$ref" --ignore-scripts --no-audit --no-fund ng-bank-account-validator@2.0.0
node scripts/export-compatibility.mjs "$ref/node_modules/ng-bank-account-validator"
git diff -- tests/fixtures/sdk.json
uv run pytest tests/test_compatibility.py --no-cov
```

Only regeneration requires Node.js. The exporter uses synthetic data and
intercepts provider requests locally.

## License

MIT
