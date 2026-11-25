from uuid import UUID

from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from notification.application.follow import follow
from notification.application.ports import InboxEntry

ME = UUID("0191a0de-0000-7000-8000-0000000000aa")
SOMEBODY = UUID("0191a0de-0000-7000-8000-0000000000bb")


def entry(number: int, user: UUID = ME) -> InboxEntry:
    return InboxEntry(number, user, UUID(int=number), "video_ready", f"Video {number}", None)


async def no_wait(_seconds: float) -> None:
    return None


def inbox_of(*entries: InboxEntry) -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork(InMemoryDatabase(inbox=list(entries)))


async def test_a_new_follower_gets_only_what_comes_after_it_connected():
    work = inbox_of(entry(1), entry(2))
    stream = follow(work.inbox, ME, after_id=None, poll_seconds=0, sleep=no_wait)

    assert await anext(stream) is None  # nothing new: a beat that keeps the connection alive
    work.inbox.staged.append(entry(3))
    assert (await anext(stream)) == entry(3)


async def test_a_follower_that_comes_back_with_the_last_id_it_saw_gets_what_it_missed_in_order():
    work = inbox_of(entry(1), entry(2), entry(3), entry(4, SOMEBODY), entry(5))
    stream = follow(work.inbox, ME, after_id=2, poll_seconds=0, sleep=no_wait)

    assert [await anext(stream), await anext(stream)] == [entry(3), entry(5)]  # not the one of somebody else
