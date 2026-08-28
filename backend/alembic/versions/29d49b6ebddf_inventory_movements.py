"""inventory_movements (consumo real de inventario)

Revision ID: 29d49b6ebddf
Revises: cae673c84a1e
Create Date: 2026-08-28

Incremento 3 del Módulo 04 (10_MODULE_04_SPEC.md v1.3 §D, §E): tabla nueva,
no existía todavía (confirmado: no quedó pendiente de los Incrementos 1/2,
que solo dejaron `units_of_measure`/`ingredients`/`ingredient_stocks`/
`recipes`/`recipe_items`). Insert-only, sin UPDATE/DELETE físico.

`ingredient_stock_id` apunta a `ingredient_stocks` (corrección v1.3, no a
`ingredients` directamente). `purchase_receipt_item_id`/
`inventory_count_item_id` son UUID simples sin FK (las tablas de Compras/
Conteo físico no existen todavía, mismo patrón que columnas de referencia
futura ya usado en incrementos anteriores). `movimiento_reversa_de_id` es
auto-referencia (reversión de un consumo al cancelar un ítem, §E.3).

Sin sincronización de permisos: este incremento no agrega ningún código
nuevo al catálogo (ver `domain/permissions/catalog.py`) — solo amplía el
alcance de `order_items.cancel_in_progress`, ya sembrado desde Módulo 02
Incremento 1.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "29d49b6ebddf"
down_revision = "cae673c84a1e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ingredient_stock_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("order_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("purchase_receipt_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("inventory_count_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancellation_reason_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("movimiento_reversa_de_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cantidad", sa.Numeric(12, 4), nullable=False),
        sa.Column("costo_unitario", sa.Numeric(12, 4), nullable=False),
        sa.Column("stock_anterior", sa.Numeric(12, 4), nullable=False),
        sa.Column("stock_posterior", sa.Numeric(12, 4), nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_stock_id"],
            ["ingredient_stocks.id"],
            name="fk_inventory_movements_ingredient_stock_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id"], ["order_items.id"], name="fk_inventory_movements_order_item_id"
        ),
        sa.ForeignKeyConstraint(
            ["cancellation_reason_id"],
            ["cancellation_reasons.id"],
            name="fk_inventory_movements_cancellation_reason_id",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_reversa_de_id"],
            ["inventory_movements.id"],
            name="fk_inventory_movements_movimiento_reversa_de_id",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"], ["users.id"], name="fk_inventory_movements_usuario_id"
        ),
    )
    op.create_index(
        "ix_inventory_movements_ingredient_stock_id",
        "inventory_movements",
        ["ingredient_stock_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_movements_order_item_id",
        "inventory_movements",
        ["order_item_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_movements_movimiento_reversa_de_id",
        "inventory_movements",
        ["movimiento_reversa_de_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_movements_usuario_id", "inventory_movements", ["usuario_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_movements_usuario_id", table_name="inventory_movements")
    op.drop_index(
        "ix_inventory_movements_movimiento_reversa_de_id", table_name="inventory_movements"
    )
    op.drop_index("ix_inventory_movements_order_item_id", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_ingredient_stock_id", table_name="inventory_movements")
    op.drop_table("inventory_movements")
