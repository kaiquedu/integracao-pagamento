from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

# pool_pre_ping descarta conexões que o banco já fechou, comum depois de reiniciar o Postgres.
engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)

# expire_on_commit=False permite ler os atributos do objeto depois do commit sem nova query,
# o que em modo async evitaria um erro de lazy load.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
