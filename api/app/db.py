from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(settings.database_url, echo=False, future=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


def asyncpg_dsn() -> str:
    """The database URL as plain asyncpg takes it — for the connections that are no
    session: the live relay's LISTEN and the background lock (``app/live.py``,
    ``app/background.py``)."""
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)
