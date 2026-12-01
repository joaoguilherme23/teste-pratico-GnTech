from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.models.observacao import Observacao
from app.schemas.observacao import ObservacaoListSchema, ObservacaoPublicSchema

router = APIRouter(prefix="/api/v1/weather-observations", tags=["weather-observations"])


def _validar_data_horario(nome: str, valor: datetime | None) -> None:
    if valor is not None and (valor.tzinfo is None or valor.utcoffset() is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"'{nome}' deve incluir fuso horário.",
        )


@router.get("", response_model=ObservacaoListSchema)
async def listar_observacoes(
    db: Annotated[AsyncSession, Depends(get_session)],
    cidade_id: Annotated[int | None, Query(gt=0)] = None,
    cidade: Annotated[str | None, Query(min_length=1, max_length=120)] = None,
    inicio: datetime | None = None,
    fim: datetime | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ObservacaoListSchema:
    _validar_data_horario("inicio", inicio)
    _validar_data_horario("fim", fim)
    if inicio is not None and fim is not None and inicio > fim:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="'inicio' deve ser anterior ou igual a 'fim'.",
        )

    statement = select(Observacao)
    if cidade_id is not None:
        statement = statement.where(Observacao.cidade_id == cidade_id)
    if cidade is not None:
        statement = statement.where(Observacao.cidade.ilike(f"%{cidade.strip()}%"))
    if inicio is not None:
        statement = statement.where(Observacao.observado_em >= inicio)
    if fim is not None:
        statement = statement.where(Observacao.observado_em <= fim)
    statement = statement.order_by(Observacao.observado_em.desc(), Observacao.id.desc())
    statement = statement.offset(offset).limit(limit)

    observacoes = list((await db.scalars(statement)).all())
    return ObservacaoListSchema(items=observacoes, offset=offset, limit=limit)


@router.get("/{observacao_id}", response_model=ObservacaoPublicSchema)
async def obter_observacao(
    observacao_id: UUID,
    db: Annotated[AsyncSession, Depends(get_session)],
) -> Observacao:
    observacao = await db.get(Observacao, observacao_id)
    if observacao is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Observação não encontrada.",
        )
    return observacao
