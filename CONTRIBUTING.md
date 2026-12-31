# Contributing to ng-bank-account-validator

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

### README examples

Each fenced Python block in the README runs in its own namespace during
pytest. Keep examples self-contained. When adding a provider example, extend
`tests/test_readme.py` to call its functions with synthetic inputs and check
the results. The tests replace HTTPX requests with local responses.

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
