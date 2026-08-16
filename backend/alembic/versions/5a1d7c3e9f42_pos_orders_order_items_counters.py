"""pos: orders, order_items, order_item_modifiers, order_daily_counters

Revision ID: 5a1d7c3e9f42
Revises: 3f8b1e6c9a2d
Create Date: 2026-08-16

Incremento 1 del Módulo 02: crear orden (mesa/mostrador), correlativo diario
por local, apertura transaccional de mesa, alta de ítems con modificadores,
cancelación de ítem en el tramo nuevo/recibido, y los 7 permisos nuevos de
06_MODULE_02_SPEC.md §G.

Sincronización de permisos (02_ARCHITECTURE.md §3, "Regla de sincronización a
futuro"): esta migración inserta los 7 códigos nuevos en el catálogo global
`permissions` y otorga cada uno al rol ADMIN de TODA empresa ya existente,
vía filas reales en `role_permissions` — ADMIN conserva "todos los permisos"
como invariante de datos, no como lógica especial en el código. Los presets
de GERENTE/CAJERO/GARZÓN/COCINA para empresas ya existentes no se sincronizan
aquí (la arquitectura solo exige ADMIN); un ADMIN puede ajustarlos manualmente
vía `PATCH /roles/{id}/permissions` (ya existente desde el Incremento 1), o
re-ejecutar `scripts/seed_rbac.py` para esa empresa.
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "5a1d7c3e9f42"
down_revision = "3f8b1e6c9a2d"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("orders.create", "pos.orders", "Crear una orden (mesa o mostrador)"),
    ("orders.view", "pos.orders", "Ver órdenes de la empresa/local"),
    ("orders.cancel", "pos.orders", "Anular una orden completa"),
    (
        "order_items.manage",
        "pos.order_items",
        "Agregar ítems a una orden y cancelarlos desde nuevo/recibido",
    ),
    (
        "order_items.update_kitchen_status",
        "pos.order_items",
        "Transicionar un ítem entre recibido, en_preparacion y listo",
    ),
    ("order_items.deliver", "pos.order_items", "Marcar un ítem como entregado"),
    (
        "order_items.cancel_in_progress",
        "pos.order_items",
        "Cancelar un ítem en en_preparacion o listo (exclusivo GERENTE/ADMIN, con motivo)",
    ),
)


def upgrade() -> None:
    # --- order_daily_counters ---------------------------------------------
    op.create_table(
        "order_daily_counters",
        sa.Column("location_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fecha", sa.Date(), primary_key=True),
        sa.Column("ultimo_numero", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_order_daily_counters_location_id"
        ),
    )

    # --- orders -------------------------------------------------------------
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("numero_diario", sa.Integer(), nullable=False),
        sa.Column("client_request_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column(
            "estado_servicio", sa.String(length=20), nullable=False, server_default="abierta"
        ),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("descuento_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("propina_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("cancellation_reason_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancelacion_detalle", sa.Text(), nullable=True),
        sa.Column("anulada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anulada_por", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_orders_company_id"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], name="fk_orders_location_id"),
        sa.ForeignKeyConstraint(["table_id"], ["tables.id"], name="fk_orders_table_id"),
        sa.ForeignKeyConstraint(["usuario_id"], ["users.id"], name="fk_orders_usuario_id"),
        sa.ForeignKeyConstraint(
            ["cancellation_reason_id"],
            ["cancellation_reasons.id"],
            name="fk_orders_cancellation_reason_id",
        ),
        sa.ForeignKeyConstraint(["anulada_por"], ["users.id"], name="fk_orders_anulada_por"),
    )
    op.create_index("ix_orders_company_id", "orders", ["company_id"], unique=False)
    op.create_index("ix_orders_location_id", "orders", ["location_id"], unique=False)
    op.create_index("ix_orders_table_id", "orders", ["table_id"], unique=False)
    op.create_index("ix_orders_usuario_id", "orders", ["usuario_id"], unique=False)

    # --- order_items ----------------------------------------------------
    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_variant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("client_request_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("cantidad", sa.Numeric(10, 2), nullable=False),
        sa.Column("precio_unitario", sa.Numeric(12, 2), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False, server_default="nuevo"),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancellation_reason_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancelacion_detalle", sa.Text(), nullable=True),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column("enviado_a_cocina_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("en_preparacion_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("listo_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entregado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_order_items_order_id"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_order_items_product_id"),
        sa.ForeignKeyConstraint(
            ["product_variant_id"],
            ["product_variants.id"],
            name="fk_order_items_product_variant_id",
        ),
        sa.ForeignKeyConstraint(
            ["cancellation_reason_id"],
            ["cancellation_reasons.id"],
            name="fk_order_items_cancellation_reason_id",
        ),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"], unique=False)
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"], unique=False)
    op.create_index(
        "ix_order_items_product_variant_id", "order_items", ["product_variant_id"], unique=False
    )

    # --- order_item_modifiers --------------------------------------------
    op.create_table(
        "order_item_modifiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("modifier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id"], ["order_items.id"], name="fk_order_item_modifiers_order_item_id"
        ),
        sa.ForeignKeyConstraint(
            ["modifier_id"], ["modifiers.id"], name="fk_order_item_modifiers_modifier_id"
        ),
    )
    op.create_index(
        "ix_order_item_modifiers_order_item_id", "order_item_modifiers", ["order_item_id"], unique=False
    )
    op.create_index(
        "ix_order_item_modifiers_modifier_id", "order_item_modifiers", ["modifier_id"], unique=False
    )

    # --- catálogo de permisos + sincronización a ADMIN de empresas existentes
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
    # No revierte los permisos/role_permissions sembrados (mismo criterio que
    # el resto de catálogos del sistema: una vez sembrados, no se eliminan en
    # un downgrade de esquema).
    op.drop_index("ix_order_item_modifiers_modifier_id", table_name="order_item_modifiers")
    op.drop_index("ix_order_item_modifiers_order_item_id", table_name="order_item_modifiers")
    op.drop_table("order_item_modifiers")

    op.drop_index("ix_order_items_product_variant_id", table_name="order_items")
    op.drop_index("ix_order_items_product_id", table_name="order_items")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")

    op.drop_index("ix_orders_usuario_id", table_name="orders")
    op.drop_index("ix_orders_table_id", table_name="orders")
    op.drop_index("ix_orders_location_id", table_name="orders")
    op.drop_index("ix_orders_company_id", table_name="orders")
    op.drop_table("orders")

    op.drop_table("order_daily_counters")
