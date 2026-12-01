"""Cria a tabela de observações meteorológicas.

Revision ID: 0001_initial_observacoes
Revises:
Create Date: 2026-12-01 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_observacoes"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "observacoes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cidade_id", sa.BigInteger(), nullable=False),
        sa.Column("provedor", sa.String(length=50), nullable=False),
        sa.Column("cidade", sa.String(length=120), nullable=False),
        sa.Column("pais", sa.String(length=2), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("temperatura", sa.Float(), nullable=False),
        sa.Column("umidade", sa.SmallInteger(), nullable=False),
        sa.Column("descricao", sa.String(length=255), nullable=False),
        sa.Column("velocidade_vento", sa.Float(), nullable=False),
        sa.Column("observado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "coletado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_observacoes_latitude"),
        sa.CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_observacoes_longitude",
        ),
        sa.CheckConstraint("umidade >= 0 AND umidade <= 100", name="ck_observacoes_umidade"),
        sa.CheckConstraint("velocidade_vento >= 0", name="ck_observacoes_velocidade_vento"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "cidade_id",
            "observado_em",
            name="uq_observacoes_cidade_id_observado_em",
        ),
    )
    op.create_index(
        "ix_observacoes_observado_em_id",
        "observacoes",
        ["observado_em", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_observacoes_observado_em_id", table_name="observacoes")
    op.drop_table("observacoes")
