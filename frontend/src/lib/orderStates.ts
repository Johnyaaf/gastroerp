/**
 * Enums de estado de órdenes/ítems restringidos en el cliente
 * (07_FRONTEND_MODULE_02_SPEC.md §H, §O: `estado` en `GET /orders` no tiene
 * validación en el backend — acepta cualquier string y devuelve 0
 * resultados silenciosamente ante un typo. El frontend se autoimpone el
 * enum real para no poder mandar un valor inválido sin darse cuenta).
 *
 * `cerrada` (09_FRONTEND_MODULE_03_SPEC.md §7.4, Bloque 2 de Caja): ajuste
 * mecánico sobre el comentario anterior — cuando este archivo se escribió,
 * ningún caso de uso del frontend producía `cerrada` todavía (era exclusivo
 * del backend). Desde Bloque 2, `POST /orders/{id}/close` sí la produce
 * (`PaymentPanel`), así que el frontend la contempla como cualquier otro
 * estado real.
 */

export const ORDER_SERVICE_STATES = ['abierta', 'en_preparacion', 'servida', 'cerrada', 'anulada'] as const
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
