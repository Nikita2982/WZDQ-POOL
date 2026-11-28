from sqlalchemy import DateTime, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from config.settings import get_settings
from database.models import Base

settings = get_settings()
engine: AsyncEngine = create_async_engine(settings.database_url, future=True, echo=False)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_track_columns)
        await conn.run_sync(_ensure_miniapp_member_columns)


async def close_db() -> None:
    await engine.dispose()


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


def _ensure_track_columns(sync_conn) -> None:
    inspector = inspect(sync_conn)
    columns = {column["name"] for column in inspector.get_columns("tracks")}
    if "storage_bucket" not in columns:
        sync_conn.execute(text("ALTER TABLE tracks ADD COLUMN storage_bucket VARCHAR(255)"))
    if "storage_key" not in columns:
        sync_conn.execute(text("ALTER TABLE tracks ADD COLUMN storage_key VARCHAR(1024)"))


def _ensure_miniapp_member_columns(sync_conn) -> None:
    inspector = inspect(sync_conn)
    if "miniapp_members" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("miniapp_members")}
    if "subscription_expires_at" not in columns:
        column_type = DateTime(timezone=True).compile(dialect=sync_conn.dialect)
        sync_conn.execute(text(
            f"ALTER TABLE miniapp_members ADD COLUMN subscription_expires_at {column_type}"
        ))
