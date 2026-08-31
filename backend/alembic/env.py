import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from gastroerp.core.config import get_settings
from gastroerp.infrastructure.db.session import Base

# Importar aquí todos los módulos de modelos ORM para que Alembic los
# detecte al autogenerar migraciones. Se van agregando a medida que se
# construye cada módulo (empezando por CORE).
from gastroerp.domain.companies import models as companies_models  # noqa: F401
from gastroerp.domain.locations import models as locations_models  # noqa: F401
from gastroerp.domain.roles import models as roles_models  # noqa: F401
from gastroerp.domain.permissions import models as permissions_models  # noqa: F401
from gastroerp.domain.users import models as users_models  # noqa: F401
from gastroerp.domain.auth import models as auth_models  # noqa: F401
from gastroerp.domain.audit import models as audit_models  # noqa: F401
from gastroerp.domain.categories import models as categories_models  # noqa: F401
from gastroerp.domain.tables import models as tables_models  # noqa: F401
from gastroerp.domain.kitchen_stations import models as kitchen_stations_models  # noqa: F401
from gastroerp.domain.payment_methods import models as payment_methods_models  # noqa: F401
from gastroerp.domain.cancellation_reasons import models as cancellation_reasons_models  # noqa: F401
from gastroerp.domain.products import models as products_models  # noqa: F401
from gastroerp.domain.modifier_groups import models as modifier_groups_models  # noqa: F401
from gastroerp.domain.orders import models as orders_models  # noqa: F401
from gastroerp.domain.cash import models as cash_models  # noqa: F401
from gastroerp.domain.units_of_measure import models as units_of_measure_models  # noqa: F401
from gastroerp.domain.ingredients import models as ingredients_models  # noqa: F401
from gastroerp.domain.recipes import models as recipes_models  # noqa: F401
from gastroerp.domain.inventory_movements import models as inventory_movements_models  # noqa: F401
from gastroerp.domain.suppliers import models as suppliers_models  # noqa: F401
from gastroerp.domain.purchase_orders import models as purchase_orders_models  # noqa: F401
from gastroerp.domain.purchases import models as purchases_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = settings.database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable: AsyncEngine = create_async_engine(settings.database_url)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
