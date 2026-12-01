from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class CoordenadasSchema(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DadosClimaSchema(CoordenadasSchema):
    """Dados normalizados e validados recebidos do provedor externo."""

    cidade_id: int = Field(gt=0)
    provedor: str = Field(default="openweather", min_length=1, max_length=50)
    cidade: str = Field(min_length=1, max_length=120)
    pais: str = Field(min_length=2, max_length=2)
    temperatura: float
    umidade: int = Field(ge=0, le=100)
    descricao: str = Field(min_length=1, max_length=255)
    velocidade_vento: float = Field(ge=0)
    observado_em: AwareDatetime

    @field_validator("observado_em")
    @classmethod
    def normalizar_observado_em(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class ObservacaoPublicSchema(DadosClimaSchema):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    coletado_em: AwareDatetime


class ObservacaoListSchema(BaseModel):
    items: list[ObservacaoPublicSchema]
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
