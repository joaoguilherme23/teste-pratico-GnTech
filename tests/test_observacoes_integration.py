from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import cli
from app.core.database import get_engine, get_session, get_session_factory
from app.core.settings import get_settings
from app.main import app
from app.models.observacao import Observacao
from app.schemas.observacao import DadosClimaSchema
from app.services.observacoes import salvar_observacao


def integration_url() -> str:
    value = os.getenv("TEST_DATABASE_URL")
    if not value:
        pytest.skip("TEST_DATABASE_URL não definido; integração PostgreSQL não é segura sem ele.")
    database = make_url(value).database or ""
    if not database.endswith("_test"):
        pytest.fail("TEST_DATABASE_URL deve apontar para banco cujo nome termine em _test.")
    return value


@pytest_asyncio.fixture
async def database() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(integration_url(), pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


def climate(city_id: int, observed_at: datetime, *, city: str = "Cidade QA") -> DadosClimaSchema:
    return DadosClimaSchema(
        cidade_id=city_id,
        cidade=city,
        pais="BR",
        latitude=-23.55,
        longitude=-46.63,
        temperatura=21.5,
        umidade=62,
        descricao="nublado",
        velocidade_vento=2.5,
        observado_em=observed_at,
    )


async def remove_cities(factory: async_sessionmaker[AsyncSession], city_ids: set[int]) -> None:
    async with factory() as db:
        async with db.begin():
            await db.execute(delete(Observacao).where(Observacao.cidade_id.in_(city_ids)))


@pytest.mark.integration
@pytest.mark.asyncio
async def test_save_duplicate_and_concurrent_collection_returns_same_id(
    database: async_sessionmaker[AsyncSession],
) -> None:
    city_id = 1_000_000_000_000 + (uuid4().int % 1_000_000_000_000_000)
    data = climate(city_id, datetime(2025, 2, 1, tzinfo=UTC))
    try:

        async def persist() -> Observacao:
            async with database() as db:
                return await salvar_observacao(db, data)

        concurrent = await asyncio.gather(persist(), persist())
        async with database() as db:
            repeated = await salvar_observacao(db, data)
            count = await db.scalar(
                select(func.count()).select_from(Observacao).where(Observacao.cidade_id == city_id)
            )
        assert len({item.id for item in concurrent}) == 1
        assert repeated.id == concurrent[0].id
        assert count == 1
    finally:
        await remove_cities(database, {city_id})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_get_filters_time_city_and_pagination_against_postgres(
    database: async_sessionmaker[AsyncSession],
) -> None:
    city_id = 1_000_000_000_000 + (uuid4().int % 1_000_000_000_000_000)
    other_city_id = city_id + 1
    start = datetime(2025, 3, 1, tzinfo=UTC)
    city_name = f"Cidade QA {city_id}"
    other_city_name = f"Outra Cidade QA {other_city_id}"
    try:
        async with database() as db:
            for hours in (0, 1, 2):
                await salvar_observacao(
                    db, climate(city_id, start + timedelta(hours=hours), city=city_name)
                )
            await salvar_observacao(
                db, climate(other_city_id, start + timedelta(hours=3), city=other_city_name)
            )

        async def dependency() -> AsyncIterator[AsyncSession]:
            async with database() as db:
                yield db

        app.dependency_overrides[get_session] = dependency
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            page = await client.get(
                "/api/v1/weather-observations",
                params={
                    "cidade_id": city_id,
                    "inicio": start.isoformat(),
                    "fim": (start + timedelta(hours=2)).isoformat(),
                    "offset": 1,
                    "limit": 1,
                },
            )
            city = await client.get(
                "/api/v1/weather-observations", params={"cidade": other_city_name}
            )

        assert page.status_code == 200
        assert page.json()["items"][0]["observado_em"] == (
            start + timedelta(hours=1)
        ).isoformat().replace("+00:00", "Z")
        assert city.status_code == 200
        assert [item["cidade_id"] for item in city.json()["items"]] == [other_city_id]
    finally:
        app.dependency_overrides.pop(get_session, None)
        await remove_cities(database, {city_id, other_city_id})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_cli_run_persists_mocked_provider_result(
    database: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    url = integration_url()
    city_id = 1_000_000_000_000 + (uuid4().int % 1_000_000_000_000_000)
    data = climate(city_id, datetime(2025, 4, 1, tzinfo=UTC), city=f"CLI QA {city_id}")

    async def mocked_provider(
        _client: object, latitude: float, longitude: float
    ) -> DadosClimaSchema:
        assert (latitude, longitude) == (-23.55, -46.63)
        return data

    monkeypatch.setattr(cli.OpenWeatherClient, "obter_clima", mocked_provider)
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
    try:
        result = await cli.run(-23.55, -46.63)
        async with database() as db:
            count = await db.scalar(
                select(func.count()).select_from(Observacao).where(Observacao.cidade_id == city_id)
            )
        assert result.cidade_id == city_id
        assert count == 1
    finally:
        get_session_factory.cache_clear()
        get_engine.cache_clear()
        get_settings.cache_clear()
        await remove_cities(database, {city_id})
