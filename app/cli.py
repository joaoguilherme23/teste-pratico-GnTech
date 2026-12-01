from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from typing import Sequence

from pydantic import ValidationError

from app.clients.openweather import (
    OpenWeatherClient,
    OpenWeatherConfigurationError,
    OpenWeatherError,
)
from app.core.database import get_engine, get_session_factory
from app.core.settings import get_settings
from app.schemas.observacao import CoordenadasSchema, ObservacaoPublicSchema
from app.services.observacoes import salvar_observacao

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Coleta uma observação meteorológica da OpenWeather."
    )
    parser.add_argument("--latitude", required=True, type=float)
    parser.add_argument("--longitude", required=True, type=float)
    return parser


async def run(latitude: float, longitude: float) -> ObservacaoPublicSchema:
    coordenadas = CoordenadasSchema(latitude=latitude, longitude=longitude)
    dados = await OpenWeatherClient(get_settings()).obter_clima(
        coordenadas.latitude,
        coordenadas.longitude,
    )
    try:
        async with get_session_factory()() as db:
            observacao = await salvar_observacao(db, dados)
        return ObservacaoPublicSchema.model_validate(observacao)
    finally:
        if get_engine.cache_info().currsize:
            await get_engine().dispose()
            get_session_factory.cache_clear()
            get_engine.cache_clear()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        observacao = asyncio.run(run(args.latitude, args.longitude))
    except ValidationError:
        print("Argumentos ou configuração inválidos.", file=sys.stderr)
        return 2
    except OpenWeatherConfigurationError:
        print("OPENWEATHER_API_KEY é obrigatória para executar a coleta via CLI.", file=sys.stderr)
        return 2
    except OpenWeatherError as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception:
        print("Não foi possível persistir a observação meteorológica.", file=sys.stderr)
        return 1

    print(json.dumps(observacao.model_dump(mode="json"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
