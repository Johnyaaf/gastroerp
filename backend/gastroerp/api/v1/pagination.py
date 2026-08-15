"""
Paginación server-side para endpoints de listado (05_FRONTEND_MODULE_01_SPEC.md
§10: "Paginación limit/offset en todo listado"). `Page[T]` es el sobre de
respuesta — `{"items": [...], "total": N}` — que usan todos los `GET` de
listado del Módulo 01, para que el frontend pueda calcular páginas sin una
segunda request.
"""

from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


class PaginationParams(BaseModel):
    limit: int
    offset: int


def pagination_params(
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> PaginationParams:
    return PaginationParams(limit=limit, offset=offset)
