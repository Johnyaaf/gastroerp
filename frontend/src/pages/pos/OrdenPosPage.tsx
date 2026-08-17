import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import { addOrderItem, cancelOrderItem, getOrder, sendItemToKitchen } from '@/api/resources'
import type { OrderDetailResponse, OrderItemResponse, ProductResponse } from '@/api/types'
import type { OrderServiceState } from '@/lib/orderStates'
import { generateClientRequestId } from '@/lib/uuid'
import { useInterval } from '@/hooks/useInterval'
import { useToast } from '@/components/ui/Toast'
import { OrderServiceStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { useCatalog } from './CatalogContext'
import { CatalogPanel } from './CatalogPanel'
import { OrderPanel, type SendResult } from './OrderPanel'
import { ProductPickerModal, type ProductSelection } from './ProductPickerModal'
import { CancelItemModal, type CancelItemPayload } from './CancelItemModal'

const POLL_MS = 4000

/**
 * Detalle de Orden completo (Bloque 2, 07_FRONTEND_MODULE_02_SPEC.md §E.2):
 * catálogo + panel de orden, agregar ítems (persistidos de inmediato, sin
 * carrito borrador local), envío a cocina por lote con manejo de fallos
 * parciales (D2), cancelación de ítem en nuevo/recibido. "Anular orden"
 * (`orders.cancel`) y cancelación en en_preparacion/listo son Bloque 3,
 * fuera de este alcance.
 */
export function OrdenPosPage() {
  const { orderId } = useParams<{ orderId: string }>()
  const { hasPermission } = useAuth()
  const toast = useToast()
  const catalog = useCatalog()
  const canManageItems = hasPermission('order_items.manage')

  const [order, setOrder] = useState<OrderDetailResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'forbidden' | 'failed' | null>(null)

  const fetchOrder = useCallback(async () => {
    if (!orderId) return
    try {
      const data = await getOrder(orderId)
      setOrder(data)
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 403 ? 'forbidden' : 'failed')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => {
    setLoading(true)
    void fetchOrder()
  }, [fetchOrder])

  useInterval(fetchOrder, orderId ? POLL_MS : null)

  const [pickerProduct, setPickerProduct] = useState<ProductResponse | null>(null)
  const [addingItem, setAddingItem] = useState(false)

  const [cancelTarget, setCancelTarget] = useState<OrderItemResponse | null>(null)
  const [cancelingItem, setCancelingItem] = useState(false)

  const [sending, setSending] = useState(false)
  const [sendResults, setSendResults] = useState<SendResult[] | null>(null)

  const isCancelled = order?.estado_servicio === 'anulada'

  function handleSelectProduct(product: ProductResponse) {
    if (isCancelled || !canManageItems) return
    const hasVariants = catalog.getVariantsForProduct(product.id).length > 0
    const hasModifierGroups = catalog.getModifierGroupsForProduct(product.id).length > 0
    if (!hasVariants && !hasModifierGroups) {
      void handleAddItem(product, { productVariantId: null, modifierIds: [], comentario: null })
      return
    }
    setPickerProduct(product)
  }

  async function handleAddItem(product: ProductResponse, selection: ProductSelection) {
    if (!order) return
    setAddingItem(true)
    try {
      await addOrderItem(order.id, {
        client_request_id: generateClientRequestId(),
        product_id: product.id,
        cantidad: '1',
        product_variant_id: selection.productVariantId,
        comentario: selection.comentario,
        modifier_ids: selection.modifierIds,
      })
      await fetchOrder()
      setPickerProduct(null)
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo agregar el producto.')
    } finally {
      setAddingItem(false)
    }
  }

  async function handleConfirmCancelItem(payload: CancelItemPayload) {
    if (!order || !cancelTarget) return
    setCancelingItem(true)
    try {
      await cancelOrderItem(order.id, cancelTarget.id, {
        cancellation_reason_id: payload.cancellationReasonId,
        cancelacion_detalle: payload.detalle,
      })
      await fetchOrder()
      setCancelTarget(null)
      toast.success('Ítem cancelado.')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo cancelar el ítem.')
    } finally {
      setCancelingItem(false)
    }
  }

  async function handleSendToKitchen() {
    if (!order) return
    const pending = order.items.filter((item) => item.estado === 'nuevo')
    if (pending.length === 0) return

    setSending(true)
    setSendResults(null)
    const outcomes = await Promise.allSettled(
      pending.map(async (item) => {
        await sendItemToKitchen(order.id, item.id)
        return item
      }),
    )
    const summary: SendResult[] = outcomes.map((outcome, idx) => {
      const item = pending[idx]!
      const productName = catalog.getProductName(item.product_id)
      if (outcome.status === 'fulfilled') return { itemId: item.id, productName, ok: true }
      const reason = outcome.reason
      return {
        itemId: item.id,
        productName,
        ok: false,
        detail: reason instanceof ApiError ? reason.message : 'Error desconocido',
      }
    })
    await fetchOrder()
    setSendResults(summary)
    setSending(false)
  }

  if (loading) return <LoadingState label="Cargando orden…" />

  if (error) {
    return (
      <ErrorState
        description={
          error === 'forbidden' ? 'No tenés permiso para ver esta orden.' : 'No se pudo cargar la orden.'
        }
        action={
          <Link to="/pos" className="text-sm font-medium text-brand-700 hover:underline">
            Volver a Mesas
          </Link>
        }
      />
    )
  }

  if (!order) return null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={`Orden #${order.numero_diario}`}
        description={order.tipo === 'mesa' ? 'Mesa' : 'Mostrador'}
        action={
          <Link
            to="/pos"
            className="flex items-center gap-1.5 text-sm font-medium text-gray-600 hover:text-gray-900"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Volver a Mesas
          </Link>
        }
      />

      {isCancelled && (
        <div className="rounded-md bg-danger-50 px-4 py-3 text-sm text-danger-700 ring-1 ring-inset ring-danger-600/20">
          Esta orden fue anulada — no se pueden agregar ni enviar ítems.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_380px]">
        <Card>
          <CardHeader
            title="Catálogo"
            action={<OrderServiceStatusBadge estado={order.estado_servicio as OrderServiceState} />}
          />
          <CardBody>
            <CatalogPanel onSelectProduct={handleSelectProduct} disabled={isCancelled || !canManageItems} />
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Orden" />
          <CardBody>
            <OrderPanel
              order={order}
              canManageItems={canManageItems}
              onCancelItem={setCancelTarget}
              cancelingItemId={cancelingItem ? cancelTarget?.id ?? null : null}
              onSendToKitchen={() => void handleSendToKitchen()}
              sending={sending}
              sendResults={sendResults}
              onDismissResults={() => setSendResults(null)}
            />
          </CardBody>
        </Card>
      </div>

      <ProductPickerModal
        product={pickerProduct}
        onClose={() => setPickerProduct(null)}
        onConfirm={(selection) => pickerProduct && void handleAddItem(pickerProduct, selection)}
        submitting={addingItem}
      />

      <CancelItemModal
        open={cancelTarget !== null}
        onClose={() => setCancelTarget(null)}
        onConfirm={(payload) => void handleConfirmCancelItem(payload)}
        submitting={cancelingItem}
      />
    </div>
  )
}
