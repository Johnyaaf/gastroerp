"""core: companies y locations

Revision ID: 33790133c90a
Revises:
Create Date: 2026-08-07

Primera migración del Módulo 01 (CORE). Escrita a mano, no autogenerada,
porque este entorno de desarrollo no tiene una instancia PostgreSQL real
disponible para que Alembic la detecte automáticamente.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "33790133c90a"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("razon_social", sa.String(length=255), nullable=False),
        sa.Column("rut", sa.String(length=12), nullable=False),
        sa.Column("nombre_comercial", sa.String(length=255), nullable=True),
        sa.Column("plan", sa.String(length=20), nullable=False, server_default="lite"),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("rut", name="uq_companies_rut"),
    )

    op.create_table(
        "locations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("direccion", sa.String(length=500), nullable=True),
        sa.Column("moneda", sa.String(length=3), nullable=False, server_default="CLP"),
        sa.Column(
            "zona_horaria",
            sa.String(length=50),
            nullable=False,
            server_default="America/Santiago",
        ),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_locations_company_id"
        ),
    )
    op.create_index(
        "ix_locations_company_id", "locations", ["company_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_locations_company_id", table_name="locations")
    op.drop_table("locations")
    op.drop_table("companies")
