/**
 * Enums de estado de órdenes/ítems restringidos en el cliente
 * (07_FRONTEND_MODULE_02_SPEC.md §H, §O: `estado` en `GET /orders` no tiene
 * validación en el backend — acepta cualquier string y devuelve 0
 * resultados silenciosamente ante un typo. El frontend se autoimpone el
 * enum real para no poder mandar un valor inválido sin darse cuenta).
 *
 * `cerrada` existe en el enum del backend por compatibilidad futura con el
 * Módulo de Caja, pero ningún caso de uso de este módulo la produce nunca
 * (§F) — el frontend no la contempla, tal como indica la spec.
 */

export const ORDER_SERVICE_STATES = ['abierta', 'en_preparacion', 'servida', 'anulada'] as const
export type OrderServiceState = (typeof ORDER_SERVICE_STATES)[number]

/** Subconjunto de estados de orden que corresponden a una mesa/orden con
 * actividad en curso (07_FRONTEND_MODULE_02_SPEC.md §E.1: correlación
 * mesa↔orden vía estos tres estados). */
export const ACTIVE_ORDER_SERVICE_STATES: readonly OrderServiceState[] = [
  'abierta',
  'en_preparacion',
  'servida',
]

export const ORDER_ITEM_STATES = [
  'nuevo',
  'recibido',
  'en_preparacion',
  'listo',
  'entregado',
  'cancelado',
] as const
export type OrderItemState = (typeof ORDER_ITEM_STATES)[number]
