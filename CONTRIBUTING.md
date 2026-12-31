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

## Publishing to PyPI

### One-time setup

The maintainer must enable two-factor authentication on PyPI. Before the
first upload, add a GitHub pending publisher in the
[PyPI publishing settings](https://pypi.org/manage/account/publishing/).

| Field | Value |
| --- | --- |
| PyPI project | `ng-bank-account-validator` |
| Owner | `Younggregs` |
| Repository | `ng-bank-account-validator-python` |
| Workflow filename | `publish.yml` |
| Environment | `pypi` |

The GitHub environment permits only tags matching `v*`. The publish job uses
a short-lived identity token. No PyPI password or API token belongs in the
repository. A pending publisher does not reserve the project name.
See [PyPI's first-release guide](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

### Releasing a stable version

1. Update the version in `pyproject.toml`, run `uv lock`, and review the
   installation instructions and release notes. Merge the release PR into main.
2. Run **PyPI release** manually from GitHub Actions on main for a dry run.
   Inspect the tested wheel and source archive in `python-distributions`.
   Manual runs always skip publishing.
3. Publish a stable GitHub Release at the reviewed main commit. Its tag must
   exactly match the built version with a leading `v`, for example `v1.0.0`.
   Publishing the GitHub Release triggers the live PyPI upload. Pushing a tag
   alone, saving a draft or marking a release as a prerelease skips the upload.
4. Confirm all six CI jobs and the PyPI upload succeeded. Verify the package
   version and hashes on PyPI against the workflow summary, then install the
   exact version in a fresh environment.

The release workflow uploads the same distributions tested by the Python 3.12
job after the entire matrix passes. Only the publish job receives OIDC write
permission. If an upload fails, inspect PyPI before retrying because published
files cannot be overwritten.
