from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .config import settings

pool = AsyncConnectionPool(
    settings.database_url, min_size=1, max_size=5, open=False, timeout=10,
    kwargs={"row_factory": dict_row},
)


async def migrate() -> None:
    files = sorted((Path(__file__).parent / "migrations").glob("*.sql"))
    async with pool.connection() as c:
        await c.execute("SELECT pg_advisory_xact_lock(7201)")
        await c.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY, done_at timestamptz DEFAULT now())")
        done = {r["name"] for r in await (await c.execute("SELECT name FROM migrations")).fetchall()}
        for f in files:
            if f.name not in done:
                await c.execute(f.read_text())
                await c.execute("INSERT INTO migrations (name) VALUES (%s)", (f.name,))
