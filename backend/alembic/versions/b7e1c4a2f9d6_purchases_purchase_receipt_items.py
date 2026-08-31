"""purchases, purchase_receipt_items

Revision ID: b7e1c4a2f9d6
Revises: d3f6a9c8e5b7
Create Date: 2026-08-31

Incremento 2 del Módulo 05 (12_MODULE_05_SPEC.md v1.1 §D): `purchases`
(recepción real, `purchase_order_id` NULLABLE — D3, recepción sin orden
previa) + `purchase_receipt_items` (incluye `cantidad_devuelta NUMERIC
DEFAULT 0`, reservada para la devolución del Incremento 3, todavía sin
escritor real).

Agrega el `ForeignKeyConstraint` real de
`inventory_movements.purchase_receipt_item_id` (§D, "cambio a tabla
existente") — existía como columna reservada sin FK desde el Módulo 01,
ahora que `purchase_receipt_items` existe. Se agrega también el índice que
le faltaba (mismo criterio que el resto de columnas de origen de
`inventory_movements`, ej. `order_item_id`).

Sin cambios de permisos: `purchases.view`/`.manage` ya se sembraron
completos en el Incremento 1 (§L, "ningún dato semilla nuevo más allá de
los 7 permisos"), este incremento solo les da su primer caso de uso real.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b7e1c4a2f9d6"
down_revision = "d3f6a9c8e5b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- purchases -----------------------------------------------------------
    op.create_table(
        "purchases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("numero_documento", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"], ["purchase_orders.id"], name="fk_purchases_purchase_order_id"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_purchases_company_id"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], name="fk_purchases_location_id"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name="fk_purchases_supplier_id"),
        sa.ForeignKeyConstraint(["usuario_id"], ["users.id"], name="fk_purchases_usuario_id"),
    )
    op.create_index(
        "ix_purchases_purchase_order_id", "purchases", ["purchase_order_id"], unique=False
    )
    op.create_index("ix_purchases_company_id", "purchases", ["company_id"], unique=False)
    op.create_index("ix_purchases_location_id", "purchases", ["location_id"], unique=False)
    op.create_index("ix_purchases_supplier_id", "purchases", ["supplier_id"], unique=False)
    op.create_index("ix_purchases_usuario_id", "purchases", ["usuario_id"], unique=False)

    # --- purchase_receipt_items -----------------------------------------------
    op.create_table(
        "purchase_receipt_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cantidad_recibida", sa.Numeric(12, 4), nullable=False),
        sa.Column("costo_unitario_real", sa.Numeric(12, 4), nullable=False),
        sa.Column("cantidad_devuelta", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"], ["purchases.id"], name="fk_purchase_receipt_items_purchase_id"
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredients.id"], name="fk_purchase_receipt_items_ingredient_id"
        ),
    )
    op.create_index(
        "ix_purchase_receipt_items_purchase_id",
        "purchase_receipt_items",
        ["purchase_id"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_receipt_items_ingredient_id",
        "purchase_receipt_items",
        ["ingredient_id"],
        unique=False,
    )

    # --- FK real de inventory_movements.purchase_receipt_item_id -------------
    op.create_foreign_key(
        "fk_inventory_movements_purchase_receipt_item_id",
        "inventory_movements",
        "purchase_receipt_items",
        ["purchase_receipt_item_id"],
        ["id"],
    )
    op.create_index(
        "ix_inventory_movements_purchase_receipt_item_id",
        "inventory_movements",
        ["purchase_receipt_item_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inventory_movements_purchase_receipt_item_id", table_name="inventory_movements"
    )
    op.drop_constraint(
        "fk_inventory_movements_purchase_receipt_item_id",
        "inventory_movements",
        type_="foreignkey",
    )

    op.drop_index("ix_purchase_receipt_items_ingredient_id", table_name="purchase_receipt_items")
    op.drop_index("ix_purchase_receipt_items_purchase_id", table_name="purchase_receipt_items")
    op.drop_table("purchase_receipt_items")

    op.drop_index("ix_purchases_usuario_id", table_name="purchases")
    op.drop_index("ix_purchases_supplier_id", table_name="purchases")
    op.drop_index("ix_purchases_location_id", table_name="purchases")
    op.drop_index("ix_purchases_company_id", table_name="purchases")
    op.drop_index("ix_purchases_purchase_order_id", table_name="purchases")
    op.drop_table("purchases")
