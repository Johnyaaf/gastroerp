"""caja: permisos de CRUD de cash_registers

Revision ID: f9ce80347820
Revises: 2531fba1f0b5
Create Date: 2026-08-26

Fix de gap real post-Incremento 1 (08_MODULE_03_CAJA_SPEC.md v1.2 §G, §H):
sin ningún permiso ni endpoint para crear una `cash_register`,
`POST /cash-sessions` quedaba inutilizable en producción — no había ninguna
caja real que abrir. Agrega `cash_registers.view`/`cash_registers.manage`
al catálogo global (los otros 8 permisos de Caja ya quedaron sembrados en
`2531fba1f0b5`, no se tocan de nuevo acá).

No crea tablas: `cash_registers` ya existe desde `2531fba1f0b5`, este
incremento solo agrega el CRUD (application/ + api/) que faltaba.

Sincronización de permisos (02_ARCHITECTURE.md §3): mismo patrón que
`2531fba1f0b5`/`5a1d7c3e9f42` — inserta los 2 códigos nuevos en
`permissions` y otorga cada uno al rol ADMIN de TODA empresa ya existente.
Los presets de GERENTE/CAJERO para empresas ya existentes no se sincronizan
aquí; un ADMIN puede ajustarlos vía `PATCH /roles/{id}/permissions`.
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "f9ce80347820"
down_revision = "2531fba1f0b5"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("cash_registers.view", "caja.cash_registers", "Ver cajas configuradas de un local"),
    ("cash_registers.manage", "caja.cash_registers", "Crear, editar y desactivar cajas"),
)


def upgrade() -> None:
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
    # el resto de catálogos del sistema).
    pass
