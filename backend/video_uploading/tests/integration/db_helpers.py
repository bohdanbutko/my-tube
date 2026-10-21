from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncEngine


async def rows(engine: AsyncEngine, table: Table) -> list:
    """All the rows of a table, as another connection sees them (what is committed)."""
    async with engine.connect() as connection:
        return list((await connection.execute(select(table))).mappings())
