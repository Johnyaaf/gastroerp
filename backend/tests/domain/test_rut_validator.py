"""Tests unitarios puros del validador de RUT (módulo 11)."""

from gastroerp.domain.companies.validators import compute_check_digit, is_valid_rut


def test_accepts_valid_ruts_for_several_numbers() -> None:
    for number in (10_000_001, 12_345_678, 76_543_210, 99_999_999):
        dv = compute_check_digit(number)
        assert is_valid_rut(f"{number}-{dv}") is True


def test_rejects_wrong_check_digit() -> None:
    number = 12_345_678
    correct_dv = compute_check_digit(number)
    wrong_dv = "K" if correct_dv != "K" else "0"
    assert is_valid_rut(f"{number}-{wrong_dv}") is False


def test_accepts_dots_and_dashes_formatting() -> None:
    number = 12_345_678
    dv = compute_check_digit(number)
    assert is_valid_rut(f"12.345.678-{dv}") is True


def test_rejects_malformed_input() -> None:
    assert is_valid_rut("") is False
    assert is_valid_rut("abc") is False
    assert is_valid_rut("-") is False
