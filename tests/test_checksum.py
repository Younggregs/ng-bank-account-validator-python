import pytest

from ng_bank_account_validator import generate_check_digit, validate_checksum


@pytest.mark.parametrize(
    ("serial", "prefix", "digit"),
    [
        ("000001457", "000011", 9),
        ("000021457", "950547", 9),
        ("000000000", "000000", 0),
    ],
)
def test_check_digit(serial: str, prefix: str, digit: int) -> None:
    assert generate_check_digit(serial, prefix) == digit
    assert validate_checksum(serial + str(digit), prefix)
    assert not validate_checksum(serial + str((digit + 1) % 10), prefix)


@pytest.mark.parametrize(
    "prefix", ["011", "100011", "95054X", "000０11", "", None, 950547]
)
def test_invalid_prefix(prefix: str) -> None:
    with pytest.raises(TypeError):
        generate_check_digit("000001457", prefix)
    assert not validate_checksum("0000014579", prefix)


@pytest.mark.parametrize(
    "serial", ["", "0000014579", "00000145 ", "０００００１４５７", None, 123456789]
)
def test_invalid_serial(serial: str) -> None:
    with pytest.raises(TypeError):
        generate_check_digit(serial, "000011")


@pytest.mark.parametrize(
    "account", ["000001457", "0000014579\n", "000001457９", None, 1234567890]
)
def test_invalid_account(account: str) -> None:
    assert not validate_checksum(account, "000011")


def test_directory_code_is_not_checksum_prefix() -> None:
    assert not validate_checksum("0000014579", "000016")
