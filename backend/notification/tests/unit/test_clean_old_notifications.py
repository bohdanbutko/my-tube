from datetime import UTC, datetime, timedelta
from uuid import UUID

from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from notification.application.clean_old_notifications import CleanOldNotifications

NOW = datetime(2026, 12, 1, tzinfo=UTC)
USER, VIDEO = UUID(int=1), UUID(int=2)


async def test_entries_older_than_the_retention_are_deleted_and_newer_ones_stay():
    database = InMemoryDatabase()
    for age in (timedelta(days=40), timedelta(days=29)):
        database.now = NOW - age
        work = InMemoryUnitOfWork(database)
        await work.inbox.add(USER, VIDEO, "video_ready", f"{age.days} days old", None)
        await work.commit()
    clean = CleanOldNotifications(lambda: InMemoryUnitOfWork(database), lambda: NOW, timedelta(days=30))

    deleted = await clean()

    assert deleted == 1
    assert [entry.title for entry in database.inbox] == ["29 days old"]
