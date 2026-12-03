from collections.abc import AsyncIterator

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.database import get_session
from app.gateways.asaas.client import AsaasGateway
from app.main import app


async def test_health_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_returns_503_when_database_is_down(client: httpx.AsyncClient) -> None:
    # Porta 1: ninguém escuta nela, então a conexão é recusada na hora.
    broken_engine = create_async_engine(
        "postgresql+asyncpg://payments:payments@127.0.0.1:1/payments", poolclass=NullPool
    )
    broken_sessions = async_sessionmaker(broken_engine)

    async def broken_session() -> AsyncIterator[AsyncSession]:
        async with broken_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = broken_session
    response = await client.get("/health")
    await broken_engine.dispose()

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


async def test_app_starts_with_real_dependencies() -> None:
    # Sem overrides: usa a sessão e o gateway criados pelo lifespan, como em produção.
    app.dependency_overrides.clear()
    async with app.router.lifespan_context(app):
        assert isinstance(app.state.gateway, AsaasGateway)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as test_client:
            response = await test_client.get("/health")

    assert response.status_code == 200
    assert app.state.gateway._http.is_closed
