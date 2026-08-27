"""seed: catálogo global de cancellation_reasons

Revision ID: be1c08e69988
Revises: 2b9e4a52b6b2
Create Date: 2026-08-27

Bug real encontrado en verificación manual (no en tests): la pantalla de
solo lectura "Motivos de cancelación" del Módulo 01 mostraba "No hay
motivos configurados" contra `gastroerp` (dev/real), bloqueando cancelar
cualquier ítem/orden/pago en ese entorno — mientras que `gastroerp_test`
sí tenía las 4 filas.

Diagnóstico confirmado con evidencia real (no era drift de migraciones —
`alembic current` daba el mismo head en ambas bases): el catálogo
(`domain/cancellation_reasons/catalog.py`, 03_DATABASE.md §7) se sembraba
únicamente vía `infrastructure/db/seed.py::seed_cancellation_reasons`,
función que hasta ahora SOLO se invocaba desde fixtures de test
(`tests/conftest.py::seed_global_catalogs` y directo en
`test_orders_concurrency.py`/`test_payments_concurrency.py`, que además
committean de verdad en vez de hacer rollback por SAVEPOINT como el resto
de los tests) — nunca desde una migración, un hook de arranque, ni un
script de mantenimiento real. Es el único catálogo global del sistema con
este hueco: el otro catálogo global (`permissions`) sí tiene un camino
real (`scripts/seed_rbac.py`, ya ejercitado contra `gastroerp`), y el resto
de "catálogos" del producto (categorías, medios de pago, cajas, etc.) son
CRUD por empresa, no semillas fijas.

Esta migración cierra el hueco de raíz para que cualquier base nueva (o
existente, corriendo `alembic upgrade head`) tenga las 4 filas
automáticamente, sin depender de un paso manual que se pueda volver a
olvidar. Idempotente vía `ON CONFLICT DO NOTHING` sobre la misma
UniqueConstraint (`codigo`) que ya usa `seed_cancellation_reasons` — no
duplica filas si ya existen (como en `gastroerp_test`).
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "be1c08e69988"
down_revision = "2b9e4a52b6b2"
branch_labels = None
depends_on = None

# Mismos 4 códigos que domain/cancellation_reasons/catalog.py
# (CANCELLATION_REASONS_CATALOG) y 03_DATABASE.md §7 — no se inventa
# ningún valor nuevo acá, solo se sincroniza el mecanismo de siembra.
_CANCELLATION_REASONS = (
    ("producto_preparado_insumos_usados", "Producto preparado / insumos utilizados"),
    ("insumos_recuperables", "Producto cancelado pero insumos recuperables"),
    ("error_preparacion", "Error de preparación"),
    ("otro", "Otro"),
)


def upgrade() -> None:
    connection = op.get_bind()

    cancellation_reasons_table = sa.table(
        "cancellation_reasons",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("codigo", sa.String),
        sa.column("nombre", sa.String),
    )

    for codigo, nombre in _CANCELLATION_REASONS:
        stmt = (
            pg_insert(cancellation_reasons_table)
            .values(id=uuid.uuid4(), codigo=codigo, nombre=nombre)
            .on_conflict_do_nothing(index_elements=["codigo"])
        )
        connection.execute(stmt)


def downgrade() -> None:
    # No revierte datos sembrados (mismo criterio que
    # 7c2b4f8e1a63_backfill_admin_permissions.py y el resto de catálogos
    # del sistema) — esta migración no modifica esquema, solo datos.
    pass
