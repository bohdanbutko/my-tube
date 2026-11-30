import asyncio
from uuid import UUID

from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from notification.application.follow import follow
from notification.application.ports import InboxEntry
from notification.application.wake import Wake

ME = UUID("0191a0de-0000-7000-8000-0000000000aa")
SOMEBODY = UUID("0191a0de-0000-7000-8000-0000000000bb")


def entry(number: int, user: UUID = ME) -> InboxEntry:
    return InboxEntry(number, user, UUID(int=number), "video_ready", f"Video {number}", None)


def inbox_of(*entries: InboxEntry) -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork(InMemoryDatabase(inbox=list(entries)))


async def test_a_new_follower_gets_only_what_comes_after_it_connected():
    work = inbox_of(entry(1), entry(2))
    stream = follow(work.inbox, ME, after_id=None, wake=Wake(), wait_seconds=0)

    assert await anext(stream) is None  # nothing new: a beat that keeps the connection alive
    work.inbox.staged.append(entry(3))
    assert (await anext(stream)) == entry(3)


async def test_a_follower_that_comes_back_with_the_last_id_it_saw_gets_what_it_missed_in_order():
    work = inbox_of(entry(1), entry(2), entry(3), entry(4, SOMEBODY), entry(5))
    stream = follow(work.inbox, ME, after_id=2, wake=Wake(), wait_seconds=0)

    assert [await anext(stream), await anext(stream)] == [entry(3), entry(5)]  # not the one of somebody else


async def test_an_entry_that_is_added_reaches_the_follower_at_once_not_after_the_wait():
    work = inbox_of()
    wake = Wake()
    stream = follow(work.inbox, ME, after_id=0, wake=wake, wait_seconds=60)
    assert await anext(stream) is None

    async def next_entry_of_the_stream():
        return await anext(stream)

    next_entry = asyncio.create_task(next_entry_of_the_stream())
    await asyncio.sleep(0.05)  # the follower has looked, found nothing, and waits

    work.inbox.staged.append(entry(1))
    wake.ring()

    assert await asyncio.wait_for(next_entry, timeout=1) == entry(1)
