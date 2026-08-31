import type { PurchaseItemResponse, PurchaseReceiptItemResponse } from '@/api/types'

export interface PurchaseOrderProgressRow {
  ingredient_id: string
  pedida: number
  recibida: number
  pendiente: number
}

/**
 * Cruza `purchase_items` (lo pedido) con `purchase_receipt_items` (lo
 * recibido real, de TODAS las `purchases` vinculadas a la orden) agrupado
 * por `ingredient_id` — `GET /purchase-orders/{id}` NO trae este dato,
 * confirmado contra el OpenAPI real (13_FRONTEND_MODULE_05_SPEC.md §M
 * punto 1, §F.2). El caller es responsable de juntar `receiptItems` de
 * cada `purchase` obtenida vía `GET /purchases?purchase_order_id=X` +
 * `GET /purchases/{id}` por cada una (el listado tampoco trae `items[]`).
 *
 * Si el mismo `ingredient_id` aparece en más de un `purchase_item` de la
 * orden (no está prohibido por el backend), `pedida` se suma entre ambas
 * filas — mismo criterio que `_recalculate_purchase_order_state` del
 * backend (`application/purchases/use_cases.py`).
 */
export function calculatePurchaseOrderProgress(
  items: PurchaseItemResponse[],
  receiptItems: PurchaseReceiptItemResponse[],
): PurchaseOrderProgressRow[] {
  const pedidaByIngredient = new Map<string, number>()
  for (const item of items) {
    const previous = pedidaByIngredient.get(item.ingredient_id) ?? 0
    pedidaByIngredient.set(item.ingredient_id, previous + Number(item.cantidad_pedida))
  }

  const recibidaByIngredient = new Map<string, number>()
  for (const receiptItem of receiptItems) {
    const previous = recibidaByIngredient.get(receiptItem.ingredient_id) ?? 0
    recibidaByIngredient.set(receiptItem.ingredient_id, previous + Number(receiptItem.cantidad_recibida))
  }

  return Array.from(pedidaByIngredient.entries()).map(([ingredient_id, pedida]) => {
    const recibida = recibidaByIngredient.get(ingredient_id) ?? 0
    return { ingredient_id, pedida, recibida, pendiente: pedida - recibida }
  })
}
