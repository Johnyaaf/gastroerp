"""backfill: sincronizar ADMIN de empresas existentes con el catálogo completo de permisos

Revision ID: 7c2b4f8e1a63
Revises: 5a1d7c3e9f42
Create Date: 2026-08-16

Deuda técnica del Módulo 01: ninguna migración de los Incrementos 2 y 3
sincronizó los permisos nuevos que agregaron (locales/categorías/mesas/
estaciones/medios de pago/terminales en el Incremento 2; productos/
variantes/grupos de modificadores/modificadores en el Incremento 3) al rol
ADMIN de las empresas ya existentes en ese momento — violando la "Regla de
sincronización a futuro" de 02_ARCHITECTURE.md §3 ("ADMIN conserva 'todos
los permisos' como invariante real en la base de datos, no como lógica
especial en el código").

A diferencia de la migración del Módulo 02 Incremento 1 (que solo sincronizó
los 7 códigos que ella misma agregó), esta es una migración de backfill
genérica: recorre TODO el catálogo global de `permissions` contra CADA
empresa existente, sin importar en qué incremento se haya sembrado cada
permiso — cierra el hueco de una sola vez en vez de perseguir migración por
migración. Idempotente vía `ON CONFLICT DO NOTHING` sobre la misma
UniqueConstraint que ya usa `infrastructure/db/seed.py` — puede correr de
nuevo sin duplicar filas ni fallar si ya se ejecutó.

No es una migración de esquema (no crea/modifica tablas), solo datos — no
tiene downgrade real (mismo criterio que el resto de catálogos sembrados del
sistema: una vez otorgado, no se revierte en un downgrade de esquema).
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "7c2b4f8e1a63"
down_revision = "5a1d7c3e9f42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()

    permissions_table = sa.table("permissions", sa.column("id", postgresql.UUID(as_uuid=True)))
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

    all_permission_ids = connection.execute(sa.select(permissions_table.c.id)).scalars().all()
    admin_role_ids = connection.execute(
        sa.select(roles_table.c.id).where(roles_table.c.code == "ADMIN")
    ).scalars().all()

    for role_id in admin_role_ids:
        for permission_id in all_permission_ids:
            stmt = (
                pg_insert(role_permissions_table)
                .values(id=uuid.uuid4(), role_id=role_id, permission_id=permission_id)
                .on_conflict_do_nothing(index_elements=["role_id", "permission_id"])
            )
            connection.execute(stmt)


def downgrade() -> None:
    # No revierte datos sembrados (mismo criterio que el resto de catálogos
    # del sistema) — esta migración no modifica esquema, solo datos.
    pass
