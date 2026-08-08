"""core: locations unique constraint, categories, tables, kitchen_stations, payment_methods, pos_terminals, cancellation_reasons

Revision ID: 9c4a7d2e5f1b
Revises: 7e2f9c6a1b3d
Create Date: 2026-08-08

Incremento 2 del Módulo 01: CRUD de empresa/locales y catálogos operativos
(categorías, mesas, estaciones de cocina, medios de pago, terminales,
motivos de cancelación).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "9c4a7d2e5f1b"
down_revision = "7e2f9c6a1b3d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 04_MODULE_01_SPEC.md §F.1: "nombre obligatorio y único por empresa"
    # para locales. La tabla `locations` ya existía desde Fase 1 sin esta
    # restricción — se agrega ahora que el CRUD de locales entra en alcance.
    op.create_unique_constraint(
        "uq_locations_company_nombre", "locations", ["company_id", "nombre"]
    )

    # --- categories -------------------------------------------------------
    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_categories_company_id"),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"], name="fk_categories_parent_id"),
    )
    op.create_index("ix_categories_company_id", "categories", ["company_id"], unique=False)
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"], unique=False)

    # --- tables -------------------------------------------------------------
    op.create_table(
        "tables",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=True),
        sa.Column("zona", sa.String(length=100), nullable=True),
        sa.Column("capacidad", sa.Integer(), nullable=False),
        sa.Column("posicion_x", sa.Numeric(10, 2), nullable=True),
        sa.Column("posicion_y", sa.Numeric(10, 2), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False, server_default="libre"),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], name="fk_tables_location_id"),
        sa.UniqueConstraint("location_id", "numero", name="uq_tables_location_numero"),
    )
    op.create_index("ix_tables_location_id", "tables", ["location_id"], unique=False)

    # --- kitchen_stations ------------------------------------------------
    op.create_table(
        "kitchen_stations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_kitchen_stations_location_id"
        ),
    )
    op.create_index(
        "ix_kitchen_stations_location_id", "kitchen_stations", ["location_id"], unique=False
    )

    # --- payment_methods ------------------------------------------------
    op.create_table(
        "payment_methods",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_payment_methods_company_id"
        ),
    )
    op.create_index(
        "ix_payment_methods_company_id", "payment_methods", ["company_id"], unique=False
    )

    # --- pos_terminals ------------------------------------------------
    op.create_table(
        "pos_terminals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("proveedor", sa.String(length=100), nullable=True),
        sa.Column("codigo_comercio", sa.String(length=50), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_pos_terminals_location_id"
        ),
    )
    op.create_index("ix_pos_terminals_location_id", "pos_terminals", ["location_id"], unique=False)

    # --- cancellation_reasons (catálogo global) --------------------------
    op.create_table(
        "cancellation_reasons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("codigo", sa.String(length=50), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("codigo", name="uq_cancellation_reasons_codigo"),
    )


def downgrade() -> None:
    op.drop_table("cancellation_reasons")

    op.drop_index("ix_pos_terminals_location_id", table_name="pos_terminals")
    op.drop_table("pos_terminals")

    op.drop_index("ix_payment_methods_company_id", table_name="payment_methods")
    op.drop_table("payment_methods")

    op.drop_index("ix_kitchen_stations_location_id", table_name="kitchen_stations")
    op.drop_table("kitchen_stations")

    op.drop_index("ix_tables_location_id", table_name="tables")
    op.drop_table("tables")

    op.drop_index("ix_categories_parent_id", table_name="categories")
    op.drop_index("ix_categories_company_id", table_name="categories")
    op.drop_table("categories")

    op.drop_constraint("uq_locations_company_nombre", "locations", type_="unique")
