from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from app.clients.openweather import (
    OpenWeatherClient,
    OpenWeatherConfigurationError,
    OpenWeatherError,
    OpenWeatherPayloadError,
)
from app.core.settings import Settings

API_KEY = "synthetic-openweather-key"


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "DATABASE_URL": "postgresql+asyncpg://unused:unused@localhost/unused_test",
        "OPENWEATHER_API_KEY": API_KEY,
        "HTTP_MAX_ATTEMPTS": 3,
        "HTTP_TIMEOUT_SECONDS": 1,
    }
    values.update(overrides)
    return Settings(**values)


def weather_payload() -> dict[str, object]:
    return {
        "id": 3452925,
        "name": "Sao Paulo",
        "sys": {"country": "BR"},
        "coord": {"lat": -23.55, "lon": -46.63},
        "main": {"temp": 23.4, "humidity": 71},
        "weather": [{"description": "nublado"}],
        "wind": {"speed": 3.2},
        "dt": 1_735_689_600,
    }


def install_transport(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> None:
    """Substitui somente o transporte, mantendo a semantica real do httpx."""

    class MockedAsyncClient(httpx.AsyncClient):
        def __init__(self, *args: object, **kwargs: object) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.clients.openweather.httpx.AsyncClient", MockedAsyncClient)


@pytest.mark.asyncio
async def test_obter_clima_uses_documented_openweather_params(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=weather_payload())

    install_transport(monkeypatch, handler)

    result = await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)

    assert result.cidade == "Sao Paulo"
    assert result.observado_em == datetime(2025, 1, 1, tzinfo=UTC)
    assert len(requests) == 1
    assert requests[0].url.host == "api.openweathermap.org"
    assert dict(requests[0].url.params) == {
        "lat": "-23.55",
        "lon": "-46.63",
        "appid": API_KEY,
        "units": "metric",
        "lang": "pt_br",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("first_status", [429, 500, 503])
async def test_obter_clima_retries_limited_transient_http_errors(
    monkeypatch: pytest.MonkeyPatch, first_status: int
) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(first_status, headers={"Retry-After": "0"})
        return httpx.Response(200, json=weather_payload())

    install_transport(monkeypatch, handler)
    monkeypatch.setattr(asyncio, "sleep", lambda _: _no_sleep())

    result = await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)

    assert result.cidade_id == 3452925
    assert attempts == 2


async def _no_sleep() -> None:
    return None


@pytest.mark.asyncio
async def test_obter_clima_retries_network_failure_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("synthetic connection refused", request=request)
        return httpx.Response(200, json=weather_payload())

    install_transport(monkeypatch, handler)
    monkeypatch.setattr(asyncio, "sleep", lambda _: _no_sleep())

    assert (await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)).cidade == "Sao Paulo"
    assert attempts == 2


@pytest.mark.asyncio
async def test_obter_clima_does_not_retry_unauthorized_or_leak_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"message": "invalid API key"})

    install_transport(monkeypatch, handler)

    with pytest.raises(OpenWeatherError) as raised:
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)

    assert attempts == 1
    assert API_KEY not in str(raised.value)


@pytest.mark.asyncio
async def test_obter_clima_rejects_invalid_provider_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_transport(monkeypatch, lambda _: httpx.Response(200, json={"id": 1}))

    with pytest.raises(OpenWeatherPayloadError):
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_temperature", ["NaN", "Infinity", "-Infinity"])
async def test_obter_clima_rejects_non_finite_numeric_payloads(
    monkeypatch: pytest.MonkeyPatch, invalid_temperature: str
) -> None:
    # JSON decoders commonly accept these extensões não finitas; o domínio não pode aceitá-las.
    body = (
        '{"id":3452925,"name":"Sao Paulo","sys":{"country":"BR"},'
        '"coord":{"lat":-23.55,"lon":-46.63},"main":{"temp":'
        f'{invalid_temperature},"humidity":71}},"weather":[{{"description":"nublado"}}],'
        '"wind":{"speed":3.2},"dt":1735689600}'
    )
    install_transport(monkeypatch, lambda _: httpx.Response(200, content=body.encode()))

    with pytest.raises(OpenWeatherPayloadError):
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)


@pytest.mark.asyncio
async def test_obter_clima_does_not_retry_before_a_long_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, headers={"Retry-After": "30"})

    install_transport(monkeypatch, handler)

    with pytest.raises(OpenWeatherError):
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)

    assert attempts == 1


@pytest.mark.asyncio
async def test_obter_clima_requires_key_without_making_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json=weather_payload())

    install_transport(monkeypatch, handler)
    with pytest.raises(OpenWeatherConfigurationError):
        await OpenWeatherClient(settings(OPENWEATHER_API_KEY=None)).obter_clima(-23.55, -46.63)
    assert called is False


@pytest.mark.asyncio
async def test_obter_clima_limits_network_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    install_transport(monkeypatch, handler)
    monkeypatch.setattr(asyncio, "sleep", lambda _: _no_sleep())
    with pytest.raises(OpenWeatherError):
        await OpenWeatherClient(settings(HTTP_MAX_ATTEMPTS=3)).obter_clima(-23.55, -46.63)
    assert attempts == 3


@pytest.mark.asyncio
async def test_obter_clima_rejects_invalid_json_and_unrepresentable_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_transport(monkeypatch, lambda _: httpx.Response(200, content=b"not json"))
    with pytest.raises(OpenWeatherPayloadError):
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)

    payload = weather_payload()
    payload["dt"] = 10**100
    install_transport(monkeypatch, lambda _: httpx.Response(200, json=payload))
    with pytest.raises(OpenWeatherPayloadError):
        await OpenWeatherClient(settings()).obter_clima(-23.55, -46.63)
