import os
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
import respx
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.api.dependencies import get_gateway
from app.config import get_settings
from app.database import get_session
from app.gateways.asaas.client import AsaasGateway, build_asaas_http_client
from app.main import app
from tests.conftest import ASAAS_TEST_URL, TEST_DATABASE_URL

TABLES = "webhook_events, payments, orders, customers, products"
API_KEY = os.environ["API_KEY"]


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    # Roda as migrations de verdade, então os testes também validam o Alembic.
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    # NullPool: cada teste tem seu event loop, e conexões do asyncpg não podem ser
    # reaproveitadas entre loops.
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    yield engine
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    await engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def asaas() -> Iterator[respx.MockRouter]:
    # Qualquer chamada para fora sem mock falha, então nenhum teste fala com o Asaas real.
    with respx.mock(base_url=ASAAS_TEST_URL, assert_all_called=False) as router:
        yield router


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession], asaas: respx.MockRouter
) -> AsyncIterator[httpx.AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    async with build_asaas_http_client(get_settings()) as asaas_http:
        gateway = AsaasGateway(asaas_http)
        app.dependency_overrides[get_session] = override_session
        app.dependency_overrides[get_gateway] = lambda: gateway
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers={"X-API-Key": API_KEY}
        ) as test_client:
            yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
async def anonymous_client(client: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    # Reaproveita os overrides do client, mas sem o header X-API-Key.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client
