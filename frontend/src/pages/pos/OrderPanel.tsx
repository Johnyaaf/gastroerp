import { AlertTriangle, CheckCircle2, X } from 'lucide-react'
import { useCatalog } from './CatalogContext'
import type { OrderDetailResponse, OrderItemResponse } from '@/api/types'
import type { OrderItemState } from '@/lib/orderStates'
import { OrderItemStatusBadge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/States'

export interface SendResult {
  itemId: string
  productName: string
  ok: boolean
  detail?: string
}

/** Cancelación escalonada por estado (§O, mismo espejo que
 * `domain/orders/transitions.py::required_cancellation_permission` —
 * duplicado a propósito en el cliente porque el frontend solo
 * oculta/deshabilita, el backend sigue siendo la única fuente de verdad
 * real y responde 403 igual si algo se cuela). */
function requiredCancelPermission(estado: OrderItemState): string | null {
  if (estado === 'nuevo' || estado === 'recibido') return 'order_items.manage'
  if (estado === 'en_preparacion' || estado === 'listo') return 'order_items.cancel_in_progress'
  return null
}

interface OrderPanelProps {
  order: OrderDetailResponse
  canManageItems: boolean
  canCancelInProgress: boolean
  canDeliver: boolean
  onCancelItem: (item: OrderItemResponse) => void
  cancelingItemId: string | null
  onDeliverItem: (item: OrderItemResponse) => void
  deliveringItemId: string | null
  onSendToKitchen: () => void
  sending: boolean
  sendResults: SendResult[] | null
  onDismissResults: () => void
}

/**
 * Zona panel de orden del Detalle de Orden (§E.2/§E.3): ítems con nombre
 * resuelto vía `CatalogLookup`, total, envío a cocina por lote (D2, con
 * manejo explícito de fallos parciales), cancelación escalonada por tramo
 * (nuevo/recibido con `order_items.manage`, en_preparacion/listo con
 * `order_items.cancel_in_progress`) y entrega (`listo -> entregado`,
 * `order_items.deliver` — acción del garzón, nunca de la Vista de Cocina,
 * decisión F). Nunca optimista (§L) — cada acción espera la respuesta real
 * antes de reflejarse (el refetch completo de la orden lo dispara el
 * caller, `OrdenPosPage`).
 */
export function OrderPanel({
  order,
  canManageItems,
  canCancelInProgress,
  canDeliver,
  onCancelItem,
  cancelingItemId,
  onDeliverItem,
  deliveringItemId,
  onSendToKitchen,
  sending,
  sendResults,
  onDismissResults,
}: OrderPanelProps) {
  const catalog = useCatalog()
  const pendingItems = order.items.filter((item) => item.estado === 'nuevo')
  const canSendToKitchen = canManageItems && pendingItems.length > 0

  function canCancel(estado: OrderItemState): boolean {
    const required = requiredCancelPermission(estado)
    if (required === 'order_items.manage') return canManageItems
    if (required === 'order_items.cancel_in_progress') return canCancelInProgress
    return false
  }

  return (
    <div className="flex flex-col gap-4">
      {order.items.length === 0 ? (
        <EmptyState title="Todavía no hay ítems en esta orden" description="Agregalos desde el catálogo." />
      ) : (
        <ul className="flex flex-col divide-y divide-gray-100">
          {order.items.map((item) => (
            <OrderItemRow
              key={item.id}
              item={item}
              canCancel={canCancel(item.estado as OrderItemState)}
              canceling={cancelingItemId === item.id}
              onCancel={() => onCancelItem(item)}
              canDeliver={canDeliver && item.estado === 'listo'}
              delivering={deliveringItemId === item.id}
              onDeliver={() => onDeliverItem(item)}
              productName={catalog.getProductName(item.product_id)}
              variantName={item.product_variant_id ? catalog.getVariantName(item.product_variant_id) : null}
              modifierNames={item.modifiers.map((m) => catalog.getModifierName(m.modifier_id))}
            />
          ))}
        </ul>
      )}

      <div className="flex items-center justify-between border-t border-gray-200 pt-3 text-sm font-semibold text-gray-900">
        <span>Total</span>
        <span>${order.total}</span>
      </div>

      {canSendToKitchen && (
        <Button type="button" onClick={onSendToKitchen} isLoading={sending}>
          Enviar a cocina ({pendingItems.length})
        </Button>
      )}

      {sendResults && <SendResultsBanner results={sendResults} onDismiss={onDismissResults} />}
    </div>
  )
}

function OrderItemRow({
  item,
  canCancel,
  canceling,
  onCancel,
  canDeliver,
  delivering,
  onDeliver,
  productName,
  variantName,
  modifierNames,
}: {
  item: OrderItemResponse
  canCancel: boolean
  canceling: boolean
  onCancel: () => void
  canDeliver: boolean
  delivering: boolean
  onDeliver: () => void
  productName: string
  variantName: string | null
  modifierNames: string[]
}) {
  return (
    <li className="flex items-start justify-between gap-4 py-3 text-sm">
      <div className="min-w-0">
        <p className="font-medium text-gray-900">
          {item.cantidad}× {productName}
          {variantName && <span className="text-gray-500"> · {variantName}</span>}
        </p>
        {modifierNames.length > 0 && (
          <p className="text-xs text-gray-500">{modifierNames.join(', ')}</p>
        )}
        {item.comentario && <p className="text-xs italic text-gray-500">"{item.comentario}"</p>}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5">
        <span className="text-gray-600">${item.precio_unitario}</span>
        <OrderItemStatusBadge estado={item.estado as OrderItemState} />
        {canDeliver && (
          <Button type="button" variant="secondary" size="sm" onClick={onDeliver} isLoading={delivering}>
            Marcar entregado
          </Button>
        )}
        {canCancel && (
          <Button type="button" variant="ghost" size="sm" onClick={onCancel} isLoading={canceling}>
            Cancelar
          </Button>
        )}
      </div>
    </li>
  )
}

function SendResultsBanner({ results, onDismiss }: { results: SendResult[]; onDismiss: () => void }) {
  const failed = results.filter((r) => !r.ok)
  const succeeded = results.filter((r) => r.ok)

  return (
    <div className="rounded-md border border-gray-200 bg-gray-50 p-3 text-sm" role="status">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium text-gray-900">
          Enviados a cocina: {succeeded.length} de {results.length}
          {failed.length > 0 && ` — ${failed.length} fallaron`}
        </p>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Cerrar resultado de envío"
          className="shrink-0 rounded p-0.5 text-gray-400 hover:bg-gray-200 hover:text-gray-600"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
      {failed.length > 0 && (
        <ul className="mt-2 flex flex-col gap-1">
          {results.map((result) => (
            <li key={result.itemId} className="flex items-start gap-1.5 text-xs">
              {result.ok ? (
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600" aria-hidden="true" />
              ) : (
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-danger-600" aria-hidden="true" />
              )}
              <span className={result.ok ? 'text-gray-600' : 'text-danger-700'}>
                {result.productName}
                {!result.ok && result.detail ? `: ${result.detail}` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
