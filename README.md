# ng-bank-account-validator

Python 3.10+ library for offline, live and hybrid Nigerian bank listings, NUBAN checksums and
Paystack and Flutterwave account and card BIN lookups. A matching checksum
cannot confirm that an account exists or identify its owner.

[Quick start](#quick-start) · [API reference](#api-reference) ·
[Bank listings](#retrieve-nigerian-banks) · [Provider lookups](#paystack-and-flutterwave-lookups) ·
[Async](#asynchronous-lookups) · [Errors](#handling-failures) ·
[Directory](#offline-directory)

## New in 1.1.0

Use `get_banks()` on either client to retrieve provider listings, match them
to the bundled directory and pass selected rows through search, ranking,
checksum matching and account validation. Hybrid mode caches results per
client. Existing offline methods continue to work without credentials.

## Quick start

Install the package in a Python 3.10+ virtual environment.

```sh
python -m pip install --upgrade ng-bank-account-validator
```

Start with a Nigerian Uniform Bank Account Number (NUBAN) checksum. These
functions run locally without API keys.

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

## API reference

### Retrieve Nigerian banks

`ProviderBank` identifies a listing by provider and string code. Keep leading
zeros when storing codes. `EnrichedBank` adds a `BankMappingStatus` and only
carries a bundled `Bank` for a verified match. For example, Kuda uses
`50211` on Paystack and `090267` on Flutterwave.

`BankListResponse` is either a `Failure` or a `BankListSuccess`. Its success
mode identifies the rows in the immutable data tuple. Offline uses `Bank`,
live uses `ProviderBank`, and hybrid uses `EnrichedBank`. Call `client.get_banks()` or
`await client.get_banks()` on the server. Hybrid is the default. Both online
modes accept `timeout_ms` per HTTP operation. Offline mode makes no request
and rejects timeout overrides. Use `BANKS` directly without credentials.

```python
import os
from ng_bank_account_validator import BankRetrievalMode, Nuban, PaymentProvider

with Nuban(os.environ["FLUTTERWAVE_SECRET_KEY"], PaymentProvider.FLUTTERWAVE) as client:
    result = client.get_banks(mode="hybrid")
    if not result.status:
        raise RuntimeError(result.error_code)
    assert result.mode is BankRetrievalMode.HYBRID
    listings = [(row.name, row.provider_code) for row in result.data]
```

Hybrid keeps provider names and order. Only an active directory identity
matching both the name and provider code gets metadata. New banks remain
`UNMAPPED`. Review `CONFLICT` and `AMBIGUOUS` rows before routing. Inspect
`result.metadata.mapping_counts` and `result.metadata.warnings` for details.
A failed page discards the entire refresh.

### Select and validate a listing

Pass a successful result's `data` to `Nuban.search_banks("Kuda", banks=result.data)`,
`Nuban.rank_banks(result.data)` or `Nuban.get_possible_nuban_banks(number, result.data)`.
Each helper returns the original rows. Provider filters select the source of
a listing. Live and unmapped rows remain searchable by name and exact code.
Only verified hybrid rows gain canonical names, aliases, slug weights and
checksum prefixes. Rows without metadata score zero and retain their order
among equal scores.

Pass a selected row to `client.validate_account(number, row)`. Live and
unmapped rows work only with their source provider. Live mode skips mapping
checks. A verified row can use a different provider's explicit mapping.
Ambiguous and conflicting rows fail locally with `BANK_CODE_UNAVAILABLE`.
A string sends the provider code unchanged.

Keep the snapshot on the server. Resolve browser selections against it and
reject missing or duplicate matches. Never trust browser-supplied metadata
or mapping statuses.

### Hybrid caching

Reuse a client to share its in-memory hybrid snapshot. By default a snapshot
is fresh for 24 hours and eligible for fallback for seven days from retrieval.
Pass `bank_cache=BankCacheOptions(ttl_ms=60000, max_age_ms=3600000)` to either
client for one minute of freshness and a maximum age of one hour. Import
`BankCacheOptions` from `ng_bank_account_validator`. Pass `bank_cache=False`
to disable snapshot storage. Live and offline modes bypass the cache.

- Use `get_banks(force_refresh=True)` to refresh hybrid data immediately.
  Calls with the same timeout share a pending refresh. Cancelling one async
  caller leaves the others running.
- Call `client.clear_bank_cache()` to discard the snapshot. Earlier refreshes
  can finish for their callers but cannot repopulate the cleared cache.
- Network failures, timeouts, rate limits, provider outages and malformed
  responses can return a previous snapshot (`STALE_CACHE`) or bundled provider
  mappings (`BUNDLED_FALLBACK`). Authentication and permission errors still fail.
- If a refresh removes at least half the rows, the client keeps the eligible
  previous list with an `INCOMPLETE_SNAPSHOT` warning until another refresh
  confirms the reduction.

Check `metadata.is_stale`, `metadata.source`, `metadata.synced_at` and
`metadata.warnings` before relying on availability. Bundled fallback remains
available with storage disabled. Use live mode when a provider failure must
return an error.

Import public names from `ng_bank_account_validator`. Keep account numbers,
BINs and codes as strings. A leading zero is significant.

### Offline functions and methods

The first two functions are module exports. The remaining methods are
available on both `Nuban` and `AsyncNuban` without creating an instance.

| Call | Result |
| --- | --- |
| `generate_check_digit(serial, nuban_code)` | Integer from 0 to 9 |
| `validate_checksum(account_number, nuban_code)` | Boolean checksum match |
| `get_bank(value, property)` | First matching `Bank` or `None` |
| `get_possible_nuban_banks(account_number, banks=BANKS)` | List of checksum candidates in input order |
| `get_provider_bank_code(bank, provider)` | String, `None` or `ProviderCodeStatus.UNVERIFIED` |
| `get_provider_banks(provider, banks=BANKS)` | List of mapped, non-historical banks |
| `search_banks(query="", *, banks=BANKS, provider=None, include_historical=False, has_nuban_code=None, limit=None)` | Matching banks, exact matches first |
| `rank_banks(banks=BANKS, weights_by_slug=None)` | New list ordered by weight |

Use a positive integer for `limit`. Set `has_nuban_code=True` to include only
banks with a valid prefix, `False` for those without one, or `None` for both.
Parameters after `*` must be passed by name.

### Provider clients

Construct `Nuban(api_key, provider, *, timeout_ms=10000, bank_cache=BankCacheOptions(), transport=None)`
or `AsyncNuban` with the same arguments. Choose `PaymentProvider.PAYSTACK`
or `PaymentProvider.FLUTTERWAVE`. The environment variable names used below
are examples. Your application reads the key and passes it to the client.

| Method | Result |
| --- | --- |
| `get_banks(*, mode="hybrid", timeout_ms=None, force_refresh=False)` | `BankListResponse` |
| `clear_bank_cache()` | Clears locally on both clients without awaiting |
| `validate_account(account_number, bank_code, *, timeout_ms=None)` | `AccountValidationResponse` |
| `resolve_card_bin(first_six_digits, *, timeout_ms=None)` | `CardBinResponse` |
| `close()` on the sync client or `await aclose()` on the async client | Releases connections |

Use a positive integer timeout up to 2,147,483,647 milliseconds. Each HTTPX
operation has its own timeout, so a request can take longer overall.
A per-call override affects only that call. For tests, pass a trusted
`httpx.MockTransport` with dummy credentials. The transport receives the
authorization header.

### Response types

Account and card lookups return either `Success` with `status=True`, `message` and `data`,
or `Failure` with `status=False`, `message` and `error_code`.

| Success payload | Fields |
| --- | --- |
| `AccountData` | `account_number`, `account_name`, optional `bank_code` |
| `CardBinData` | `bin`, `bank`, `country_code`, `country_name`, `brand` (`CardBrand`), `card_type` (`CardType`), optional `linked_bank_id` |

Optional fields default to `None`. A successful account lookup does not
establish the caller's ownership of the account.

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

## Handling failures

Invalid credentials at construction (empty keys or characters outside visible
ASCII), unsupported provider arguments and invalid default timeouts raise
`ValueError`. The provider checks whether the key is authorized when you
make a request. Branch on `ValidationErrorCode` for lookup failures.

```python
from ng_bank_account_validator import Nuban, PaymentProvider, ValidationErrorCode

# A malformed account number is rejected locally before any request.
with Nuban("dummy", PaymentProvider.PAYSTACK) as client:
    result = client.validate_account("123", "011")
    assert not result.status
    assert result.error_code is ValidationErrorCode.INVALID_ACCOUNT_NUMBER
```

| Error codes | What to check |
| --- | --- |
| `INVALID_ACCOUNT_NUMBER`, `INVALID_CARD_BIN`, `INVALID_BANK_CODE` | Check digit counts and use an ASCII alphanumeric provider code. |
| `BANK_NOT_SUPPORTED`, `BANK_CODE_UNAVAILABLE` | The bank is explicitly unsupported or lacks a verified mapping. Check the provider directory. |
| `INVALID_TIMEOUT`, `INVALID_REQUEST_OPTIONS` | Check the timeout override and request inputs. |
| `AUTHENTICATION_FAILED`, `PERMISSION_DENIED` | Check the key and provider permissions on the server. |
| `RATE_LIMITED` | Pause requests and follow the provider's rate limits. |
| `REQUEST_TIMEOUT`, `NETWORK_ERROR`, `PROVIDER_UNAVAILABLE` | Check connectivity and service availability. |
| `PROVIDER_ERROR`, `INVALID_RESPONSE` | The provider rejected the request or returned an unexpected response. |

The shared enum also includes `UNSUPPORTED_PROVIDER`, `REQUEST_CANCELLED`
and `UNKNOWN_ERROR` for SDK compatibility. Python raises `ValueError` for an
unsupported constructor provider and propagates async task cancellation.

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
Codes require an exact match ignoring case. A provider filter selects mapped directory banks or listings from that
provider and restricts code matches to its codes. Exact results precede
partial names. Omit the query to filter only, or pass a custom sequence with
`banks=`. Historical records are hidden unless `include_historical=True`.

Ranking returns a new list with higher weights first and historical records
last. Ties keep their input order. A valid slug override takes priority over
the record weight, then the bundled shortlist weight. Missing weights default
to zero. Use finite nonnegative weights, including zero to reset a preference.

## Bank records

Construct `Bank` with keyword arguments. Supply an integer `id` and nonblank
strings for `slug`, `name` and `code`. Optional fields include `aliases`,
`provider_codes`, `historical_reason` (`"merged"` or `"revoked"`), `nuban_code`,
`old_code` and `weight`.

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

## Contributing

See the [contributor guide](https://github.com/Younggregs/ng-bank-account-validator-python/blob/main/CONTRIBUTING.md)
for local checks, package verification, directory updates and compatibility fixtures.

## Author

[Retzam Danladi](https://github.com/Younggregs)

## License

MIT
