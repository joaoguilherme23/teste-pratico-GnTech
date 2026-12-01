from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.settings import Settings
from app.schemas.observacao import CoordenadasSchema, DadosClimaSchema


class OpenWeatherError(Exception):
    """Falha segura na comunicação com o provedor de clima."""


class OpenWeatherConfigurationError(OpenWeatherError):
    """A chave de API necessária para a coleta não foi configurada."""


class OpenWeatherPayloadError(OpenWeatherError):
    """A resposta recebida não segue o contrato mínimo esperado."""


class OpenWeatherClient:
    _BASE_URL = "https://api.openweathermap.org/data/2.5/weather"
    _MAX_RETRY_AFTER_SECONDS = 5.0

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def obter_clima(self, latitude: float, longitude: float) -> DadosClimaSchema:
        coordenadas = CoordenadasSchema(latitude=latitude, longitude=longitude)
        api_key = self._settings.OPENWEATHER_API_KEY
        if api_key is None or not api_key.get_secret_value():
            raise OpenWeatherConfigurationError("Chave da OpenWeather não configurada.")

        params = {
            "lat": coordenadas.latitude,
            "lon": coordenadas.longitude,
            "appid": api_key.get_secret_value(),
            "units": "metric",
            "lang": "pt_br",
        }
        timeout = httpx.Timeout(self._settings.HTTP_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(timeout=timeout) as client:
            for tentativa in range(1, self._settings.HTTP_MAX_ATTEMPTS + 1):
                try:
                    response = await client.get(self._BASE_URL, params=params)
                except httpx.RequestError as error:
                    if tentativa == self._settings.HTTP_MAX_ATTEMPTS:
                        if isinstance(error, httpx.TimeoutException):
                            raise OpenWeatherError(
                                "A consulta ao provedor de clima excedeu o tempo limite."
                            ) from None
                        raise OpenWeatherError(
                            "Não foi possível conectar ao provedor de clima."
                        ) from None
                    await asyncio.sleep(self._delay(tentativa))
                    continue

                if response.status_code == 200:
                    return self._validar_payload(response)

                retryable = response.status_code == 429 or 500 <= response.status_code < 600
                if retryable and tentativa < self._settings.HTTP_MAX_ATTEMPTS:
                    delay = self._delay(tentativa, response.headers.get("Retry-After"))
                    if delay is None:
                        raise OpenWeatherError(
                            "O provedor solicitou uma espera maior que o limite desta coleta. "
                            "Tente novamente mais tarde."
                        )
                    await asyncio.sleep(delay)
                    continue
                if response.status_code in (401, 403):
                    raise OpenWeatherError("A credencial do provedor de clima foi recusada.")
                if response.status_code == 429:
                    raise OpenWeatherError(
                        "O limite de consultas do provedor de clima foi atingido."
                    )
                if 500 <= response.status_code < 600:
                    raise OpenWeatherError("O provedor de clima está temporariamente indisponível.")
                raise OpenWeatherError("O provedor de clima não pôde atender a solicitação.")

        raise OpenWeatherError("O provedor de clima não pôde atender a solicitação.")

    def _delay(self, tentativa: int, retry_after: str | None = None) -> float | None:
        if retry_after:
            parsed_retry_after = self._parse_retry_after(retry_after)
            if parsed_retry_after is not None:
                if parsed_retry_after > self._MAX_RETRY_AFTER_SECONDS:
                    return None
                return parsed_retry_after
        return min(float(2 ** (tentativa - 1)), self._MAX_RETRY_AFTER_SECONDS)

    @staticmethod
    def _parse_retry_after(value: str) -> float | None:
        try:
            seconds = float(value)
            return max(seconds, 0.0) if math.isfinite(seconds) else None
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
            except (TypeError, ValueError, IndexError):
                return None
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            return max((retry_at - datetime.now(UTC)).total_seconds(), 0.0)

    @staticmethod
    def _validar_payload(response: httpx.Response) -> DadosClimaSchema:
        try:
            payload: dict[str, Any] = response.json()
            weather = payload["weather"]
            if not isinstance(weather, list) or not weather:
                raise KeyError("weather")
            return DadosClimaSchema(
                cidade_id=payload["id"],
                cidade=payload["name"],
                pais=payload["sys"]["country"],
                latitude=payload["coord"]["lat"],
                longitude=payload["coord"]["lon"],
                temperatura=payload["main"]["temp"],
                umidade=payload["main"]["humidity"],
                descricao=weather[0]["description"],
                velocidade_vento=payload["wind"]["speed"],
                observado_em=datetime.fromtimestamp(payload["dt"], tz=UTC),
            )
        except (KeyError, TypeError, ValueError, OverflowError, OSError, ValidationError) as error:
            raise OpenWeatherPayloadError("A resposta do provedor de clima é inválida.") from error
