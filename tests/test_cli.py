from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app import cli
from app.clients.openweather import OpenWeatherConfigurationError
from app.schemas.observacao import ObservacaoPublicSchema


def collected_observation() -> ObservacaoPublicSchema:
    return ObservacaoPublicSchema(
        id=uuid4(),
        cidade_id=3550308,
        provedor="openweather",
        cidade="Sao Paulo",
        pais="BR",
        latitude=-23.55,
        longitude=-46.63,
        temperatura=21.2,
        umidade=60,
        descricao="nublado",
        velocidade_vento=2.5,
        observado_em=datetime(2025, 1, 1, tzinfo=UTC),
        coletado_em=datetime(2025, 1, 1, tzinfo=UTC),
    )


def test_cli_valid_coordinates_prints_collected_observation(monkeypatch, capsys) -> None:
    async def fake_run(latitude: float, longitude: float) -> ObservacaoPublicSchema:
        assert (latitude, longitude) == (-23.55, -46.63)
        return collected_observation()

    monkeypatch.setattr(cli, "run", fake_run)
    assert cli.main(["--latitude", "-23.55", "--longitude", "-46.63"]) == 0
    assert '"cidade": "Sao Paulo"' in capsys.readouterr().out


def test_cli_rejects_coordinates_outside_geographic_ranges(capsys) -> None:
    assert cli.main(["--latitude", "91", "--longitude", "0"]) == 2
    assert "Argumentos ou configuração inválidos." in capsys.readouterr().err


def test_cli_reports_missing_provider_key_without_database_access(monkeypatch, capsys) -> None:
    async def missing_key(_: float, __: float) -> ObservacaoPublicSchema:
        raise OpenWeatherConfigurationError("synthetic key is missing")

    monkeypatch.setattr(cli, "run", missing_key)

    assert cli.main(["--latitude", "0", "--longitude", "0"]) == 2
    assert "OPENWEATHER_API_KEY é obrigatória" in capsys.readouterr().err
