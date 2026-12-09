import pytest

from video_uploading.domain.details import MAX_DESCRIPTION_LENGTH, MAX_TITLE_LENGTH, Description, Title
from video_uploading.domain.errors import InvalidUpload


def test_a_title_is_trimmed():
    assert Title("  Cats on a roof  ").value == "Cats on a roof"


@pytest.mark.parametrize("value", ["", "   ", "x" * (MAX_TITLE_LENGTH + 1)])
def test_a_title_that_is_empty_or_too_long_is_rejected_by_name(value: str):
    with pytest.raises(InvalidUpload) as error:
        Title(value)

    assert error.value.field == "title"


CONTROL_CHARACTERS = ["two\nlines", "carriage\rreturn", "a\ttab", "nul\x00byte"]


@pytest.mark.parametrize("value", CONTROL_CHARACTERS, ids=["lf", "cr", "tab", "nul"])
def test_a_title_with_a_line_break_or_another_control_character_is_rejected(value: str):
    """A title goes into the subject of an email, where a line break is not allowed."""
    with pytest.raises(InvalidUpload) as error:
        Title(value)

    assert error.value.field == "title"


def test_a_description_may_have_line_breaks():
    assert Description("one\ntwo").value == "one\ntwo"


def test_a_title_of_the_longest_allowed_length_is_accepted():
    assert len(Title("x" * MAX_TITLE_LENGTH).value) == MAX_TITLE_LENGTH


def test_a_description_may_be_empty_and_is_trimmed():
    assert Description("").value == ""
    assert Description("  about cats \n").value == "about cats"


def test_a_description_that_is_too_long_is_rejected_by_name():
    with pytest.raises(InvalidUpload) as error:
        Description("x" * (MAX_DESCRIPTION_LENGTH + 1))

    assert error.value.field == "description"
