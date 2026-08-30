"""Endpoint de lectura de inventory_movements (10_MODULE_04_SPEC.md v1.5
§D, §H, §K.4, Incremento 4). Solo lectura — sin endpoint de escritura
manual, categoría B (ajustes/conteo físico) sigue fuera de alcance."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.inventory_movements import use_cases
from gastroerp.core.security import require_permission
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/inventory-movements", tags=["inventory-movements"])


class InventoryMovementResponse(BaseModel):
    id: uuid.UUID
    ingredient_stock_id: uuid.UUID
    # Aditivo puro (10_MODULE_04_SPEC.md v1.7 §K.6, Incremento 5): derivados
    # de `ingredient_stock_id` en el caso de uso, no columnas propias del
    # modelo — sin ellos, el frontend no podía resolver "Ingrediente"/"Local"
    # en el listado sin un filtro activo (gap de contrato reportado en el
    # Bloque 3 de frontend).
    ingredient_id: uuid.UUID
    location_id: uuid.UUID
    tipo: str
    order_item_id: uuid.UUID | None
    purchase_receipt_item_id: uuid.UUID | None
    inventory_count_item_id: uuid.UUID | None
    cancellation_reason_id: uuid.UUID | None
    movimiento_reversa_de_id: uuid.UUID | None
    cantidad: Decimal
    costo_unitario: Decimal
    stock_anterior: Decimal
    stock_posterior: Decimal
    usuario_id: uuid.UUID
    observacion: str | None
    created_at: datetime

    @classmethod
    def from_model(
        cls, movement: InventoryMovement, *, ingredient_id: uuid.UUID, location_id: uuid.UUID
    ) -> "InventoryMovementResponse":
        return cls(
            id=movement.id,
            ingredient_stock_id=movement.ingredient_stock_id,
            ingredient_id=ingredient_id,
            location_id=location_id,
            tipo=movement.tipo,
            order_item_id=movement.order_item_id,
            purchase_receipt_item_id=movement.purchase_receipt_item_id,
            inventory_count_item_id=movement.inventory_count_item_id,
            cancellation_reason_id=movement.cancellation_reason_id,
            movimiento_reversa_de_id=movement.movimiento_reversa_de_id,
            cantidad=movement.cantidad,
            costo_unitario=movement.costo_unitario,
            stock_anterior=movement.stock_anterior,
            stock_posterior=movement.stock_posterior,
            usuario_id=movement.usuario_id,
            observacion=movement.observacion,
            created_at=movement.created_at,
        )


@router.get("", response_model=Page[InventoryMovementResponse])
async def list_inventory_movements(
    ingredient_id: uuid.UUID | None = Query(default=None),
    location_id: uuid.UUID | None = Query(default=None),
    tipo: str | None = Query(default=None),
    fecha_desde: date | None = Query(default=None),
    fecha_hasta: date | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("inventory.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[InventoryMovementResponse]:
    movements, total = await use_cases.list_inventory_movements(
        session,
        auth,
        ingredient_id=ingredient_id,
        location_id=location_id,
        tipo=tipo,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(
        items=[
            InventoryMovementResponse.from_model(m, ingredient_id=iid, location_id=lid)
            for m, iid, lid in movements
        ],
        total=total,
    )
