"""
CLI para ejecutar el seed de roles/permisos de una empresa existente.

Uso:
    python scripts/seed_rbac.py <company_id>

Idempotente: correrlo varias veces sobre la misma empresa no duplica filas.
"""

import asyncio
import sys
import uuid

sys.path.insert(0, ".")

from gastroerp.infrastructure.db.seed import seed_company_roles_and_permissions  # noqa: E402
from gastroerp.infrastructure.db.session import AsyncSessionLocal  # noqa: E402


async def main(company_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        await seed_company_roles_and_permissions(session, company_id)
        await session.commit()
    print(f"Seed de roles/permisos aplicado a la empresa {company_id}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python scripts/seed_rbac.py <company_id>")
        sys.exit(1)
    asyncio.run(main(uuid.UUID(sys.argv[1])))
