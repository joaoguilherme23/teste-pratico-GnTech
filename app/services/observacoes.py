from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.observacao import Observacao
from app.schemas.observacao import DadosClimaSchema


async def salvar_observacao(db: AsyncSession, dados: DadosClimaSchema) -> Observacao:
    """Persiste uma coleta uma única vez, inclusive sob requisições concorrentes."""

    async with db.begin():
        stmt = (
            insert(Observacao)
            .values(**dados.model_dump())
            .on_conflict_do_nothing(constraint="uq_observacoes_cidade_id_observado_em")
            .returning(Observacao)
        )
        observacao = (await db.execute(stmt)).scalar_one_or_none()
        if observacao is None:
            observacao = await db.scalar(
                select(Observacao).where(
                    Observacao.cidade_id == dados.cidade_id,
                    Observacao.observado_em == dados.observado_em,
                )
            )
            if observacao is None:
                raise RuntimeError("Observação conflitante não encontrada após a inserção.")

    return observacao
