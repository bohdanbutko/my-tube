import pytest

from auth.domain.errors import InvalidPassword
from auth.domain.password import MAX_LENGTH, MIN_LENGTH, Password


def test_a_password_of_allowed_length_is_accepted():
    assert Password("x" * MIN_LENGTH).value == "x" * MIN_LENGTH
    assert Password("x" * MAX_LENGTH).value == "x" * MAX_LENGTH


@pytest.mark.parametrize("length", [0, MIN_LENGTH - 1, MAX_LENGTH + 1])
def test_a_password_that_is_too_short_or_too_long_is_rejected(length: int):
    with pytest.raises(InvalidPassword):
        Password("x" * length)


def test_a_password_does_not_show_up_in_logs_or_tracebacks():
    password = Password("correct horse battery")

    assert "correct" not in repr(password)
    assert "correct" not in str(password)
