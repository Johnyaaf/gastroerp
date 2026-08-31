"""
Punto de entrada de GastroERP.

Comando de arranque local (sin Docker, igual que VANTIS):
    uvicorn gastroerp.main:gastroerp --reload

Nota de convención: siguiendo el mismo patrón que usas en VANTIS, la
instancia de FastAPI se llama con el nombre del proyecto, no "app".
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from gastroerp.api.v1 import (
    auth,
    cancellation_reasons,
    cash_registers,
    cash_sessions,
    categories,
    companies,
    health,
    ingredients,
    inventory_movements,
    kitchen_stations,
    locations,
    modifier_groups,
    orders,
    payment_methods,
    payments,
    products,
    purchase_orders,
    purchases,
    recipes,
    roles,
    suppliers,
    tables,
    units_of_measure,
    users,
)
from gastroerp.core.config import get_settings
from gastroerp.core.error_handlers import register_error_handlers

gastroerp = FastAPI(
    title="GastroERP API",
    version="0.1.0",
    description="ERP/POS gastronómico — Módulo 01: Core / Configuración y Maestros",
)

settings = get_settings()

# CORS por whitelist configurable (CORS_ALLOWED_ORIGINS), nunca "*". Si no se
# configura ningún origen, no se agrega el middleware: el navegador bloquea
# todo por defecto, que es el estado seguro.
if settings.cors_allowed_origins_list:
    gastroerp.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

register_error_handlers(gastroerp)

gastroerp.include_router(health.router, prefix="/api/v1", tags=["health"])
gastroerp.include_router(auth.router, prefix="/api/v1")
gastroerp.include_router(users.router, prefix="/api/v1")
gastroerp.include_router(roles.router, prefix="/api/v1")
gastroerp.include_router(companies.router, prefix="/api/v1")
gastroerp.include_router(locations.router, prefix="/api/v1")
gastroerp.include_router(categories.router, prefix="/api/v1")
gastroerp.include_router(tables.router, prefix="/api/v1")
gastroerp.include_router(kitchen_stations.router, prefix="/api/v1")
gastroerp.include_router(payment_methods.router, prefix="/api/v1")
gastroerp.include_router(cancellation_reasons.router, prefix="/api/v1")
gastroerp.include_router(products.router, prefix="/api/v1")
gastroerp.include_router(modifier_groups.router, prefix="/api/v1")
gastroerp.include_router(orders.router, prefix="/api/v1")
gastroerp.include_router(cash_registers.router, prefix="/api/v1")
gastroerp.include_router(cash_sessions.router, prefix="/api/v1")
gastroerp.include_router(payments.router, prefix="/api/v1")
gastroerp.include_router(units_of_measure.router, prefix="/api/v1")
gastroerp.include_router(ingredients.router, prefix="/api/v1")
gastroerp.include_router(recipes.router, prefix="/api/v1")
gastroerp.include_router(inventory_movements.router, prefix="/api/v1")
gastroerp.include_router(suppliers.router, prefix="/api/v1")
gastroerp.include_router(purchase_orders.router, prefix="/api/v1")
gastroerp.include_router(purchases.router, prefix="/api/v1")
