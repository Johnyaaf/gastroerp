"""
Punto de entrada de GastroERP.

Comando de arranque local (sin Docker, igual que VANTIS):
    uvicorn gastroerp.main:gastroerp --reload

Nota de convención: siguiendo el mismo patrón que usas en VANTIS, la
instancia de FastAPI se llama con el nombre del proyecto, no "app".
"""

from fastapi import FastAPI

from gastroerp.api.v1 import health

gastroerp = FastAPI(
    title="GastroERP API",
    version="0.1.0",
    description="ERP/POS gastronómico — Módulo 01: Core / Configuración y Maestros",
)

gastroerp.include_router(health.router, prefix="/api/v1", tags=["health"])
