from collections.abc import Callable, Sequence


def cut_page[Item, Cursor](
    found: Sequence[Item], limit: int, cursor_of: Callable[[Item], Cursor]
) -> tuple[tuple[Item, ...], Cursor | None]:
    """A page and where the next one starts, from what a read model found when it was asked for one item more than
    the page: that extra item is how we know a next page exists."""
    page = found[:limit]
    return tuple(page), cursor_of(page[-1]) if len(found) > limit else None
