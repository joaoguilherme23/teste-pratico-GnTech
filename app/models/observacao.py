from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Observacao(Base):
    __tablename__ = "observacoes"
    __table_args__ = (
        UniqueConstraint("cidade_id", "observado_em", name="uq_observacoes_cidade_id_observado_em"),
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_observacoes_latitude"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_observacoes_longitude"),
        CheckConstraint("umidade >= 0 AND umidade <= 100", name="ck_observacoes_umidade"),
        CheckConstraint("velocidade_vento >= 0", name="ck_observacoes_velocidade_vento"),
        Index("ix_observacoes_observado_em_id", "observado_em", "id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    cidade_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    provedor: Mapped[str] = mapped_column(String(50), nullable=False)
    cidade: Mapped[str] = mapped_column(String(120), nullable=False)
    pais: Mapped[str] = mapped_column(String(2), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    temperatura: Mapped[float] = mapped_column(Float, nullable=False)
    umidade: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    descricao: Mapped[str] = mapped_column(String(255), nullable=False)
    velocidade_vento: Mapped[float] = mapped_column(Float, nullable=False)
    observado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    coletado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
