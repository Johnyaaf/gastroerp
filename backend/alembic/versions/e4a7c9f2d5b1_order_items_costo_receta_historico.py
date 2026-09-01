"""order_items: costo_receta_historico + permisos de reportes

Revision ID: e4a7c9f2d5b1
Revises: b7e1c4a2f9d6
Create Date: 2026-08-31

Incremento 1 del Módulo 06 (14_MODULE_06_SPEC.md v1.0 §D, §G): agrega
`order_items.costo_receta_historico NUMERIC(12,4) NULLABLE` — snapshot fijo
del costo de receta consumido, mismo principio de histórico fijo que
`precio_unitario`. Se fija en `send_to_kitchen` (Módulo 02/04, aplicación),
no en esta migración — nullable sin backfill: no hay forma de reconstruir
el costo exacto de ventas ya cerradas antes de este incremento, y ese es
justamente el valor correcto para ellas ("sin costo registrado", no cero,
§F.3), no una aproximación a rellenar.

Sincronización de permisos (02_ARCHITECTURE.md §3, mismo patrón que
`d3f6a9c8e5b7`): inserta los 3 códigos nuevos de §G en el catálogo global
`permissions` y otorga cada uno al rol ADMIN de TODA empresa ya existente.
Los presets de GERENTE/BODEGA (§G, ya cerrados en la spec) para empresas ya
existentes NO se sincronizan aquí (mismo criterio documentado en
`65aba32a27e2`/`d3f6a9c8e5b7`) — re-ejecutar `scripts/seed_rbac.py` para esa
empresa si hace falta, o ajustar vía `PATCH /roles/{id}/permissions`.
"""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "e4a7c9f2d5b1"
down_revision = "b7e1c4a2f9d6"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("reports.view.sales", "reports.sales", "Ver reporte de ventas"),
    (
        "reports.view.profitability",
        "reports.profitability",
        "Ver reporte de rentabilidad y food cost",
    ),
    ("reports.view.inventory", "reports.inventory", "Ver reporte de mermas de inventario"),
)


def upgrade() -> None:
    op.add_column(
        "order_items",
        sa.Column("costo_receta_historico", sa.Numeric(12, 4), nullable=True),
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
    op.drop_column("order_items", "costo_receta_historico")
    # No revierte los permisos/role_permissions sembrados (mismo criterio
    # que el resto de catálogos del sistema).
