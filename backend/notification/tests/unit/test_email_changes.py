from uuid import UUID

from in_memory import InMemoryDatabase, InMemoryUnitOfWork, RecordingMailer

from notification.application.notifications import Notifications

AUTHOR = UUID("0191a0de-0000-7000-8000-0000000000aa")
VIDEO = UUID("0191a0de-0000-7000-8000-000000000001")


async def test_after_an_email_change_the_next_notification_goes_to_the_new_address():
    database, mailer = InMemoryDatabase(), RecordingMailer()
    notifications = Notifications(lambda: InMemoryUnitOfWork(database), mailer)
    await notifications.user_registered(AUTHOR, "old@example.com")
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")

    await notifications.email_changed(AUTHOR, "new@example.com")
    await notifications.video_ready(VIDEO)

    assert [mail.to for mail in mailer.sent] == ["new@example.com"]


async def test_a_change_of_the_address_delivers_what_waited_for_an_address():
    database, mailer = InMemoryDatabase(), RecordingMailer()
    notifications = Notifications(lambda: InMemoryUnitOfWork(database), mailer)
    await notifications.video_uploaded(VIDEO, AUTHOR, "Cats on a roof")
    await notifications.video_ready(VIDEO)  # the author has no address yet

    await notifications.email_changed(AUTHOR, "new@example.com")

    assert [mail.to for mail in mailer.sent] == ["new@example.com"]
