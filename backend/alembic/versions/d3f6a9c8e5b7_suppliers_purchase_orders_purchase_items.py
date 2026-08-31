"""suppliers, purchase_orders, purchase_items

Revision ID: d3f6a9c8e5b7
Revises: 29d49b6ebddf
Create Date: 2026-08-31

Incremento 1 del Módulo 05 (12_MODULE_05_SPEC.md v1.0 §D, §E, §G):
`suppliers` (company-scoped) + `purchase_orders`/`purchase_items`
(`purchase_orders` location-scoped, §D2, mismo criterio que
`ingredient_stocks`). `purchase_orders.estado` reserva los 5 valores
completos del dominio (`borrador, enviada, recibida_parcial,
recibida_completa, cancelada`) en una sola migración — mismo criterio ya
usado en `inventory_movements.tipo` (10_MODULE_04_SPEC.md §D) — pero este
incremento solo escribe/transiciona entre `borrador`/`enviada`/`cancelada`
(§K, Incremento 1); `recibida_parcial`/`recibida_completa` quedan
reservados para cuando exista `purchases` (Incremento 2, todavía no
existe en este esquema).

Sin cambios a `inventory_movements` todavía: la FK real de
`purchase_receipt_item_id` (§D, "cambio a tabla existente") depende de que
`purchase_receipt_items` exista, eso es Incremento 2 — fuera de alcance.

Sincronización de permisos (02_ARCHITECTURE.md §3, mismo patrón que
`65aba32a27e2`/`7c2b4f8e1a63`): inserta los 7 códigos nuevos de §G en el
catálogo global `permissions` y otorga cada uno al rol ADMIN de TODA
empresa ya existente. Los presets de GERENTE/BODEGA (§G, ya cerrados en la
spec) para empresas ya existentes NO se sincronizan aquí (la arquitectura
solo exige ADMIN, mismo criterio documentado en `65aba32a27e2`) —
re-ejecutar `scripts/seed_rbac.py` para esa empresa si hace falta, o
ajustar vía `PATCH /roles/{id}/permissions`.
"""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "d3f6a9c8e5b7"
down_revision = "29d49b6ebddf"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("suppliers.view", "purchasing.suppliers", "Ver proveedores de la empresa"),
    ("suppliers.manage", "purchasing.suppliers", "Crear, editar y desactivar proveedores"),
    ("purchase_orders.view", "purchasing.purchase_orders", "Ver órdenes de compra de un local"),
    (
        "purchase_orders.manage",
        "purchasing.purchase_orders",
        "Crear, editar, enviar y cancelar órdenes de compra",
    ),
    ("purchases.view", "purchasing.purchases", "Ver recepciones de compras"),
    ("purchases.manage", "purchasing.purchases", "Registrar recepciones de compras"),
    (
        "purchases.return",
        "purchasing.purchases",
        "Registrar una devolución a proveedor (acción sensible, revierte stock ya recibido)",
    ),
)


def upgrade() -> None:
    # --- suppliers ---------------------------------------------------------
    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("rut", sa.String(length=12), nullable=False),
        sa.Column("condiciones_pago", sa.String(length=255), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_suppliers_company_id"),
    )
    op.create_index("ix_suppliers_company_id", "suppliers", ["company_id"], unique=False)

    # --- purchase_orders -----------------------------------------------------
    op.create_table(
        "purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False, server_default="borrador"),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_purchase_orders_company_id"
        ),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_purchase_orders_location_id"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.id"], name="fk_purchase_orders_supplier_id"
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["users.id"], name="fk_purchase_orders_usuario_id"),
    )
    op.create_index(
        "ix_purchase_orders_company_id", "purchase_orders", ["company_id"], unique=False
    )
    op.create_index(
        "ix_purchase_orders_location_id", "purchase_orders", ["location_id"], unique=False
    )
    op.create_index(
        "ix_purchase_orders_supplier_id", "purchase_orders", ["supplier_id"], unique=False
    )
    op.create_index(
        "ix_purchase_orders_usuario_id", "purchase_orders", ["usuario_id"], unique=False
    )

    # --- purchase_items ------------------------------------------------------
    op.create_table(
        "purchase_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cantidad_pedida", sa.Numeric(12, 4), nullable=False),
        sa.Column("costo_unitario_estimado", sa.Numeric(12, 4), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"],
            ["purchase_orders.id"],
            name="fk_purchase_items_purchase_order_id",
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredients.id"], name="fk_purchase_items_ingredient_id"
        ),
    )
    op.create_index(
        "ix_purchase_items_purchase_order_id", "purchase_items", ["purchase_order_id"], unique=False
    )
    op.create_index(
        "ix_purchase_items_ingredient_id", "purchase_items", ["ingredient_id"], unique=False
    )

    # --- catálogo de permisos + ADMIN de empresas existentes ------------------
    connection = op.get_bind()

    permissions_table = sa.table(
        "permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("modulo", sa.String),
        sa.column("descripcion", sa.String),
    )
    roles_table = sa.table(
        "roles",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
    )
    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("role_id", postgresql.UUID(as_uuid=True)),
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
    )

    permission_ids: dict[str, uuid.UUID] = {}
    for code, modulo, descripcion in NEW_PERMISSIONS:
        permission_id = uuid.uuid4()
        stmt = (
            pg_insert(permissions_table)
            .values(id=permission_id, code=code, modulo=modulo, descripcion=descripcion)
            .on_conflict_do_nothing(index_elements=["code"])
            .returning(permissions_table.c.id)
        )
        result = connection.execute(stmt).scalar_one_or_none()
        if result is None:
            result = connection.execute(
                sa.select(permissions_table.c.id).where(permissions_table.c.code == code)
            ).scalar_one()
        permission_ids[code] = result

    admin_role_ids = connection.execute(
        sa.select(roles_table.c.id).where(roles_table.c.code == "ADMIN")
    ).scalars().all()

    for role_id in admin_role_ids:
        for permission_id in permission_ids.values():
            stmt = (
                pg_insert(role_permissions_table)
                .values(id=uuid.uuid4(), role_id=role_id, permission_id=permission_id)
                .on_conflict_do_nothing(index_elements=["role_id", "permission_id"])
            )
            connection.execute(stmt)


def downgrade() -> None:
    op.drop_index("ix_purchase_items_ingredient_id", table_name="purchase_items")
    op.drop_index("ix_purchase_items_purchase_order_id", table_name="purchase_items")
    op.drop_table("purchase_items")

    op.drop_index("ix_purchase_orders_usuario_id", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_supplier_id", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_location_id", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_company_id", table_name="purchase_orders")
    op.drop_table("purchase_orders")

    op.drop_index("ix_suppliers_company_id", table_name="suppliers")
    op.drop_table("suppliers")
    # No revierte los permisos/role_permissions sembrados (mismo criterio
    # que el resto de catálogos del sistema).
