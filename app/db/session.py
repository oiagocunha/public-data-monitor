from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import DATABASE_URL, db_ssl_required

_connect_args: dict = {}
if db_ssl_required(DATABASE_URL):
    # asyncpg: "require" = TLS sem verify-full (compativel com certificados managed)
    _connect_args["ssl"] = "require"

engine = create_async_engine(DATABASE_URL, echo=False, connect_args=_connect_args)
SessionLocal = async_sessionmaker[AsyncSession](engine, expire_on_commit=False)
