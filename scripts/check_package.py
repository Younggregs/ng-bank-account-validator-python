"""Compare built distributions with the tracked Python sources and data."""

import subprocess
import tarfile
import zipfile
from pathlib import Path

PACKAGE = "ng_bank_account_validator"


def check_files(label: str, actual: set[str], expected: set[str]) -> None:
    if actual != expected:
        raise SystemExit(
            f"{label}: missing {sorted(expected - actual)}, "
            f"unexpected {sorted(actual - expected)}"
        )


def main() -> None:
    dist = Path("dist")
    (wheel,) = dist.glob("*.whl")
    (archive,) = dist.glob("*.tar.gz")
    stem = archive.name.removesuffix(".tar.gz")
    if not stem.startswith(PACKAGE + "-") or wheel.name != f"{stem}-py3-none-any.whl":
        raise SystemExit("Expected matching source and universal wheel versions")

    tracked = set(
        subprocess.check_output(
            ["git", "ls-files", "src", "tests"], text=True
        ).splitlines()
    )
    tracked.update(
        {
            f"src/{PACKAGE}/py.typed",
            f"src/{PACKAGE}/data/banks.json",
            "tests/fixtures/sdk.json",
        }
    )
    with tarfile.open(archive) as source:
        expected = tracked | {
            "LICENSE",
            "README.md",
            "pyproject.toml",
            ".gitignore",
            "PKG-INFO",
        }
        check_files(
            "sdist",
            {m.name for m in source if m.isfile()},
            {f"{stem}/{name}" for name in expected},
        )

    with zipfile.ZipFile(wheel) as built:
        files = {name[4:] for name in tracked if name.startswith("src/")}
        metadata = {"METADATA", "WHEEL", "RECORD", "licenses/LICENSE"}
        check_files(
            "wheel",
            set(built.namelist()),
            files | {f"{stem}.dist-info/{name}" for name in metadata},
        )
        for name in files:
            if built.read(name) != (Path("src") / name).read_bytes():
                raise SystemExit(f"Wheel differs from source for {name}")
    print(f"Verified {archive.name} and {wheel.name}")


if __name__ == "__main__":
    main()
