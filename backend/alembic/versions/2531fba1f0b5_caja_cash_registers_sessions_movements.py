"""caja: cash_registers, cash_sessions, cash_movements

Revision ID: 2531fba1f0b5
Revises: 3d9e5a7c2f18
Create Date: 2026-08-17

Incremento 1 del Módulo 03: `cash_registers` + `cash_sessions` +
`cash_movements` (apertura/cierre de turno con concurrencia protegida,
movimientos manuales) y los 8 permisos nuevos de 08_MODULE_03_CAJA_SPEC.md
§G. Sin `payments` todavía (Incremento 2).

Sincronización de permisos (02_ARCHITECTURE.md §3, "Regla de sincronización a
futuro"): esta migración inserta los 8 códigos nuevos en el catálogo global
`permissions` y otorga cada uno al rol ADMIN de TODA empresa ya existente,
vía filas reales en `role_permissions` — mismo patrón ya usado en
`5a1d7c3e9f42_pos_orders_order_items_counters.py`. Los presets de
GERENTE/CAJERO/GARZÓN/COCINA/BODEGA para empresas ya existentes no se
sincronizan aquí (la arquitectura solo exige ADMIN); un ADMIN puede
ajustarlos manualmente vía `PATCH /roles/{id}/permissions`, o re-ejecutar
`scripts/seed_rbac.py` para esa empresa.
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "2531fba1f0b5"
down_revision = "3d9e5a7c2f18"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("cash_sessions.open", "caja.cash_sessions", "Abrir turno de caja"),
    ("cash_sessions.close", "caja.cash_sessions", "Cerrar turno de caja (con arqueo)"),
    ("cash_sessions.view", "caja.cash_sessions", "Ver turnos y su historial"),
    (
        "cash_sessions.manage_movements",
        "caja.cash_sessions",
        "Registrar ingresos/egresos/retiros manuales",
    ),
    ("payments.create", "caja.payments", "Registrar un pago contra una orden"),
    (
        "payments.void",
        "caja.payments",
        "Anular un pago de una orden que todavía no está cerrada",
    ),
    (
        "payments.void_after_close",
        "caja.payments",
        "Anular un pago de una orden ya cerrada (reabre la orden a servida, exclusivo ADMIN)",
    ),
    ("orders.close", "caja.payments", "Cerrar una orden (servida -> cerrada)"),
)


def upgrade() -> None:
    # --- cash_registers ------------------------------------------------
    op.create_table(
        "cash_registers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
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
            ["company_id"], ["companies.id"], name="fk_cash_registers_company_id"
        ),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_cash_registers_location_id"
        ),
    )
    op.create_index("ix_cash_registers_company_id", "cash_registers", ["company_id"], unique=False)
    op.create_index(
        "ix_cash_registers_location_id", "cash_registers", ["location_id"], unique=False
    )

    # --- cash_sessions ----------------------------------------------------
    op.create_table(
        "cash_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("cash_register_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("usuario_apertura_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fondo_inicial", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "abierta_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("cerrada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usuario_cierre_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("efectivo_esperado", sa.Numeric(12, 2), nullable=True),
        sa.Column("efectivo_contado", sa.Numeric(12, 2), nullable=True),
        sa.Column("diferencia", sa.Numeric(12, 2), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False, server_default="abierta"),
        sa.ForeignKeyConstraint(
            ["cash_register_id"], ["cash_registers.id"], name="fk_cash_sessions_cash_register_id"
        ),
        sa.ForeignKeyConstraint(
            ["usuario_apertura_id"], ["users.id"], name="fk_cash_sessions_usuario_apertura_id"
        ),
        sa.ForeignKeyConstraint(
            ["usuario_cierre_id"], ["users.id"], name="fk_cash_sessions_usuario_cierre_id"
        ),
    )
    op.create_index(
        "ix_cash_sessions_cash_register_id", "cash_sessions", ["cash_register_id"], unique=False
    )
    op.create_index(
        "ix_cash_sessions_usuario_apertura_id",
        "cash_sessions",
        ["usuario_apertura_id"],
        unique=False,
    )

    # --- cash_movements -----------------------------------------------
    op.create_table(
        "cash_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("cash_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("monto", sa.Numeric(12, 2), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["cash_session_id"], ["cash_sessions.id"], name="fk_cash_movements_cash_session_id"
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["users.id"], name="fk_cash_movements_usuario_id"),
    )
    op.create_index(
        "ix_cash_movements_cash_session_id", "cash_movements", ["cash_session_id"], unique=False
    )
    op.create_index("ix_cash_movements_usuario_id", "cash_movements", ["usuario_id"], unique=False)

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
    op.drop_index("ix_cash_movements_usuario_id", table_name="cash_movements")
    op.drop_index("ix_cash_movements_cash_session_id", table_name="cash_movements")
    op.drop_table("cash_movements")

    op.drop_index("ix_cash_sessions_usuario_apertura_id", table_name="cash_sessions")
    op.drop_index("ix_cash_sessions_cash_register_id", table_name="cash_sessions")
    op.drop_table("cash_sessions")

    op.drop_index("ix_cash_registers_location_id", table_name="cash_registers")
    op.drop_index("ix_cash_registers_company_id", table_name="cash_registers")
    op.drop_table("cash_registers")
