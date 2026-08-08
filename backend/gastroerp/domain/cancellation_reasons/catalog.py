"""
Catálogo sembrado de motivos de cancelación (03_DATABASE.md §7). Códigos
fijos del sistema — no se inventan valores fuera de los ya documentados.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CancellationReasonDef:
    codigo: str
    nombre: str


CANCELLATION_REASONS_CATALOG: tuple[CancellationReasonDef, ...] = (
    CancellationReasonDef("producto_preparado_insumos_usados", "Producto preparado / insumos utilizados"),
    CancellationReasonDef("insumos_recuperables", "Producto cancelado pero insumos recuperables"),
    CancellationReasonDef("error_preparacion", "Error de preparación"),
    CancellationReasonDef("otro", "Otro"),
)
