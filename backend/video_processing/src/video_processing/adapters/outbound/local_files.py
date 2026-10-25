import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def temporary_directory(base: Path | None) -> Generator[Path]:
    """A directory for the files of one video; it is removed, with everything in it, when the work is over."""
    with tempfile.TemporaryDirectory(prefix="transcode-", dir=base) as name:
        yield Path(name)
