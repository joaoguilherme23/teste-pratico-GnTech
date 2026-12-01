from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest

from app.core.database import get_session
from app.main import app
from app.models.observacao import Observacao


def observation() -> Observacao:
    return Observacao(
        id=uuid4(),
        cidade_id=3550308,
        provedor="openweather",
        cidade="Sao Paulo",
        pais="BR",
        latitude=-23.55,
        longitude=-46.63,
        temperatura=22.1,
        umidade=65,
        descricao="nublado",
        velocidade_vento=2.3,
        observado_em=datetime(2025, 1, 1, tzinfo=UTC),
        coletado_em=datetime(2025, 1, 1, 0, 1, tzinfo=UTC),
    )


class FakeSession:
    def __init__(
        self, items: list[Observacao] | None = None, detail: Observacao | None = None
    ) -> None:
        self.items, self.detail = items or [], detail

    async def scalars(self, _statement: object) -> SimpleNamespace:
        return SimpleNamespace(all=lambda: self.items)

    async def get(self, _model: object, _id: UUID) -> Observacao | None:
        return self.detail


@pytest.fixture
def override_session() -> list[FakeSession]:
    sessions: list[FakeSession] = []

    async def dependency():
        yield sessions[-1]

    app.dependency_overrides[get_session] = dependency
    yield sessions
    app.dependency_overrides.pop(get_session, None)


@pytest.mark.asyncio
async def test_health_is_live_without_database() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_ready_connection_error_is_sanitized(override_session: list[FakeSession]) -> None:
    class FailingSession(FakeSession):
        async def execute(self, _statement: object) -> None:
            raise ConnectionRefusedError("postgres://user:secret@private-host")

    override_session.append(FailingSession())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Banco de dados temporariamente indisponível."}
    assert "secret" not in response.text


@pytest.mark.asyncio
async def test_list_returns_pagination_shape_and_items(override_session: list[FakeSession]) -> None:
    item = observation()
    override_session.append(FakeSession(items=[item]))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/api/v1/weather-observations",
            params={"cidade": "Sao", "inicio": "2025-01-01T00:00:00Z", "limit": 1, "offset": 0},
        )
    assert response.status_code == 200
    assert response.json()["offset"] == 0
    assert response.json()["limit"] == 1
    assert response.json()["items"][0]["id"] == str(item.id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {"cidade_id": 0},
        {"offset": -1},
        {"limit": 101},
        {"inicio": "2025-01-01T00:00:00"},
        {"inicio": "2025-01-02T00:00:00Z", "fim": "2025-01-01T00:00:00Z"},
    ],
)
async def test_list_rejects_invalid_filters(
    override_session: list[FakeSession], params: dict[str, object]
) -> None:
    override_session.append(FakeSession())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/weather-observations", params=params)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_detail_returns_404_when_observation_does_not_exist(
    override_session: list[FakeSession],
) -> None:
    override_session.append(FakeSession(detail=None))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(f"/api/v1/weather-observations/{uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Observação não encontrada."}
