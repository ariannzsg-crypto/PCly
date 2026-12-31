"""Async database engine and session factory."""
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def normalize_database_url(database_url: str) -> tuple[str, dict]:
    """Make managed Postgres URLs (Neon, Render, Heroku) usable with asyncpg.

    asyncpg rejects libpq-only query parameters such as ``sslmode`` and
    ``channel_binding``; translate them into asyncpg connect arguments.
    """
    if not database_url.startswith(("postgres://", "postgresql://", "postgresql+asyncpg://")):
        return database_url, {}
    url = make_url(database_url)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+asyncpg")
    query = dict(url.query)
    sslmode = str(query.pop("sslmode", "") or "").lower()
    query.pop("channel_binding", None)
    connect_args: dict = {}
    if sslmode and "ssl" not in query:
        connect_args["ssl"] = False if sslmode == "disable" else sslmode
    if url.host and "-pooler" in url.host:
        # Transaction-mode poolers cannot keep asyncpg prepared statements per session.
        query.setdefault("prepared_statement_cache_size", "0")
    return url.set(query=query).render_as_string(hide_password=False), connect_args


def create_engine_and_session(database_url: str) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    url, connect_args = normalize_database_url(database_url)
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Serverless instances are short-lived; keep the pool small for managed Postgres limits.
        kwargs["pool_size"] = 2
        kwargs["max_overflow"] = 3
        kwargs["pool_recycle"] = 300
        if connect_args:
            kwargs["connect_args"] = connect_args
    engine = create_async_engine(url, **kwargs)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    return engine, factory


async def init_models(engine: AsyncEngine) -> None:
    from . import models  # noqa: F401  (register models on Base.metadata)

    async with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            # Serialize table creation when several cold starts boot at once.
            await conn.exec_driver_sql("SELECT pg_advisory_xact_lock(hashtext('pcly.init_models'))")
        await conn.run_sync(Base.metadata.create_all)
