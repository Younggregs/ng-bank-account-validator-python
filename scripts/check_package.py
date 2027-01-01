"""Compare built distributions with the tracked Python sources and data."""

import subprocess
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

PACKAGE = "ng_bank_account_validator"


def check_files(label: str, actual: set[str], expected: set[str]) -> None:
    if actual != expected:
        raise SystemExit(
            f"{label}: missing {sorted(expected - actual)}, "
            f"unexpected {sorted(actual - expected)}"
        )


def check_metadata(raw: bytes, stem: str) -> None:
    metadata = BytesParser().parsebytes(raw, headersonly=True)
    if (
        metadata["Name"] != PACKAGE.replace("_", "-")
        or stem != f"{PACKAGE}-{metadata['Version']}"
    ):
        raise SystemExit("Distribution metadata differs from the package filename")


def main(dist: Path = Path("dist")) -> None:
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
        info = source.extractfile(f"{stem}/PKG-INFO")
        if info is None:
            raise SystemExit("Missing source metadata")
        check_metadata(info.read(), stem)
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
        check_metadata(built.read(f"{stem}.dist-info/METADATA"), stem)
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
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", type=Path, default=Path("dist"))
    main(parser.parse_args().dist)
