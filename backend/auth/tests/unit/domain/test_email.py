import pytest

from auth.domain.email import Email
from auth.domain.errors import InvalidEmail


def test_an_email_is_trimmed_and_lowercased():
    assert Email("  Ada.Lovelace@Example.COM ").value == "ada.lovelace@example.com"


def test_emails_that_differ_only_in_case_are_equal():
    assert Email("A@example.com") == Email("a@EXAMPLE.com")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "no-at-sign",
        "@example.com",
        "ada@",
        "ada@@example.com",
        "ada lovelace@example.com",
        "ada@example",
        "a" * 250 + "@example.com",
    ],
)
def test_a_malformed_email_is_rejected(text: str):
    with pytest.raises(InvalidEmail):
        Email(text)
