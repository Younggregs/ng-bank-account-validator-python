"""NUBAN check digits for banks and other financial institutions."""

_WEIGHTS = (3, 7, 3) * 5


def _digits(value: object, length: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) == length
        and value.isascii()
        and value.isdigit()
    )


def _is_nuban_code(value: str | None) -> bool:
    return value is not None and _digits(value, 6) and value.startswith(("000", "9"))


def generate_check_digit(serial: str, nuban_code: str) -> int:
    """Return the check digit for a nine-digit serial and six-digit prefix."""
    if not _digits(serial, 9):
        raise TypeError("Expected a nine-digit NUBAN serial string")
    if not _is_nuban_code(nuban_code):
        raise TypeError("Expected a six-digit NUBAN prefix starting with 000 or 9")
    total = sum(
        int(digit) * weight
        for digit, weight in zip(nuban_code + serial, _WEIGHTS, strict=True)
    )
    return -total % 10


def validate_checksum(account_number: str, nuban_code: str) -> bool:
    """Return False for malformed inputs or an incompatible check digit."""
    if not _digits(account_number, 10):
        return False
    try:
        expected = generate_check_digit(account_number[:9], nuban_code)
    except TypeError:
        return False
    return expected == int(account_number[-1])
