"""
Fixture desechable para los tests de concurrencia real del frontend POS
(07_FRONTEND_MODULE_02_SPEC.md §N: "hooks de polling y de mutación con
cliente API real contra backend de test, no mocks del cliente HTTP").

El test de apertura simultánea de mesa (409 real) y el test de apertura
simultánea de turno de caja (409 real, 09_FRONTEND_MODULE_03_SPEC.md §6,
Bloque 1) necesitan requests concurrentes de verdad contra un backend
real -- un mock de `fetch` no puede ejercitar la condición de carrera de
Postgres. Este script crea los datos reales (empresa/local/mesa/caja/
usuario ADMIN, con todos los permisos de Caja) committeados en
`gastroerp_test`, mismo patrón que `tests/api/test_orders_concurrency.py`/
`tests/api/test_cash_sessions_concurrency.py` pero invocable desde fuera de
pytest (Vitest corre en un proceso Node separado).

Uso:
    python scripts/pos_e2e_fixture.py setup              # crea datos, imprime JSON a stdout
    python scripts/pos_e2e_fixture.py cleanup <company_id>  # borra todo lo creado
"""

import asyncio
import json
import re
import sys
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, ".")  # noqa: E402

from gastroerp.core.config import get_settings  # noqa: E402
from gastroerp.domain.cash.models import CashRegister  # noqa: E402
from gastroerp.domain.companies.models import Company  # noqa: E402
from gastroerp.domain.companies.validators import compute_check_digit  # noqa: E402
from gastroerp.domain.locations.models import Location  # noqa: E402
from gastroerp.domain.roles.models import Role  # noqa: E402
from gastroerp.domain.tables.models import Table  # noqa: E402
from gastroerp.domain.users.models import User, UserLocation  # noqa: E402
from gastroerp.infrastructure.db.seed import seed_company_roles_and_permissions  # noqa: E402
from gastroerp.infrastructure.security.password import hash_password  # noqa: E402


def _test_db_url(base_url: str) -> str:
    return re.sub(r"/[^/]+$", "/gastroerp_test", base_url)


def _make_rut() -> str:
    number = 90_000_000 + (uuid.uuid4().int % 1_000_000)
    return f"{number}-{compute_check_digit(number)}"


async def setup() -> None:
    url = _test_db_url(get_settings().database_url)
    engine = create_async_engine(url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    async with session_factory() as session:
        company = Company(
            id=uuid.uuid4(), razon_social="POS E2E Fixture", rut=_make_rut(), plan="lite", activo=True
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local E2E")
        session.add(location)
        await session.flush()

        table = Table(
            id=uuid.uuid4(), location_id=location.id, numero=1, capacidad=4, estado="libre", activo=True
        )
        session.add(table)

        cash_register = CashRegister(
            id=uuid.uuid4(), company_id=company.id, location_id=location.id, nombre="Caja E2E", activo=True
        )
        session.add(cash_register)

        await seed_company_roles_and_permissions(session, company.id)
        role = (
            await session.execute(select(Role).where(Role.company_id == company.id, Role.code == "ADMIN"))
        ).scalar_one()

        password = "clave-e2e-segura-123"
        user = User(
            id=uuid.uuid4(),
            company_id=company.id,
            role_id=role.id,
            email=f"pos-e2e-{uuid.uuid4().hex[:8]}@test.com",
            password_hash=hash_password(password),
            nombre="POS E2E",
            activo=True,
        )
        session.add(user)
        await session.flush()
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location.id))

        await session.commit()

        print(
            json.dumps(
                {
                    "company_id": str(company.id),
                    "location_id": str(location.id),
                    "table_id": str(table.id),
                    "cash_register_id": str(cash_register.id),
                    "email": user.email,
                    "password": password,
                }
            )
        )

    await engine.dispose()


async def cleanup(company_id: str) -> None:
    url = _test_db_url(get_settings().database_url)
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        await conn.execute(
            text(
                "DELETE FROM order_item_modifiers WHERE order_item_id IN "
                "(SELECT id FROM order_items WHERE order_id IN "
                "(SELECT id FROM orders WHERE company_id = :cid))"
            ),
            {"cid": company_id},
        )
        await conn.execute(
            text(
                "DELETE FROM order_items WHERE order_id IN "
                "(SELECT id FROM orders WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(text("DELETE FROM orders WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(
            text(
                "DELETE FROM order_daily_counters WHERE location_id IN "
                "(SELECT id FROM locations WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        # Caja (09_FRONTEND_MODULE_03_SPEC.md Bloque 1): el test de
        # concurrencia real de apertura de turno deja cash_sessions
        # committeadas -- payments/cash_movements primero por FK, aunque
        # este fixture en particular nunca llega a crear pagos.
        await conn.execute(
            text(
                "DELETE FROM payments WHERE cash_session_id IN "
                "(SELECT cs.id FROM cash_sessions cs JOIN cash_registers cr "
                "ON cr.id = cs.cash_register_id WHERE cr.company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(
            text(
                "DELETE FROM cash_movements WHERE cash_session_id IN "
                "(SELECT cs.id FROM cash_sessions cs JOIN cash_registers cr "
                "ON cr.id = cs.cash_register_id WHERE cr.company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(
            text(
                "DELETE FROM cash_sessions WHERE cash_register_id IN "
                "(SELECT id FROM cash_registers WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(text("DELETE FROM cash_registers WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(text("DELETE FROM audit_logs WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(
            text(
                "DELETE FROM user_locations WHERE user_id IN "
                "(SELECT id FROM users WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        # El login real del test de concurrencia crea una fila en
        # refresh_tokens -- a diferencia de los fixtures de pytest (que
        # nunca hacen login real, solo firman un JWT directo), este script
        # sí lo hace, así que hay que limpiarla antes de borrar users.
        await conn.execute(
            text(
                "DELETE FROM refresh_tokens WHERE user_id IN "
                "(SELECT id FROM users WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(text("DELETE FROM users WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(
            text(
                "DELETE FROM role_permissions WHERE role_id IN "
                "(SELECT id FROM roles WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(text("DELETE FROM roles WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(
            text(
                "DELETE FROM tables WHERE location_id IN "
                "(SELECT id FROM locations WHERE company_id = :cid)"
            ),
            {"cid": company_id},
        )
        await conn.execute(text("DELETE FROM locations WHERE company_id = :cid"), {"cid": company_id})
        await conn.execute(text("DELETE FROM companies WHERE id = :cid"), {"cid": company_id})
        await conn.commit()
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: pos_e2e_fixture.py setup | cleanup <company_id>", file=sys.stderr)
        sys.exit(1)
    if sys.argv[1] == "setup":
        asyncio.run(setup())
    elif sys.argv[1] == "cleanup":
        asyncio.run(cleanup(sys.argv[2]))
    else:
        print(f"Comando desconocido: {sys.argv[1]}", file=sys.stderr)
        sys.exit(1)
