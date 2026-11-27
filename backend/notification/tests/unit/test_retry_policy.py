from aiosmtplib import SMTPConnectError
from mytube_common.auth import AuthUnavailable

from notification.consumer import RETRY


def test_a_mail_server_that_cannot_be_reached_is_an_outage_not_a_poison():
    assert RETRY.is_transient(SMTPConnectError("down"))
    assert RETRY.is_transient(ConnectionError("down"))


def test_an_auth_that_cannot_be_asked_is_an_outage_too():
    assert RETRY.is_transient(AuthUnavailable("down"))


def test_an_event_that_cannot_be_made_into_a_notification_is_a_poison():
    assert not RETRY.is_transient(ValueError("badly formed id"))
    assert not RETRY.is_transient(KeyError("title"))
