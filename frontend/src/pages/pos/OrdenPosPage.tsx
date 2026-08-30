import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import {
  addOrderItem,
  cancelOrder,
  cancelOrderItem,
  deliverItem,
  getOrder,
  sendItemToKitchen,
} from '@/api/resources'
import type { OrderDetailResponse, OrderItemResponse, ProductResponse } from '@/api/types'
import type { OrderServiceState } from '@/lib/orderStates'
import { generateClientRequestId } from '@/lib/uuid'
import { useInterval } from '@/hooks/useInterval'
import { useToast } from '@/components/ui/Toast'
import { OrderServiceStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { useCashSession } from './CashSessionContext'
import { useCatalog } from './CatalogContext'
import { CatalogPanel } from './CatalogPanel'
import { OrderPanel, type SendResult } from './OrderPanel'
import { PaymentPanel } from './PaymentPanel'
import { ProductPickerModal, type ProductSelection } from './ProductPickerModal'
import { CancellationModal, type CancellationPayload } from './CancellationModal'

const POLL_MS = 4000

/**
 * Detalle de Orden completo (07_FRONTEND_MODULE_02_SPEC.md §E.2): catálogo
 * + panel de orden, agregar ítems (persistidos de inmediato, sin carrito
 * borrador local), envío a cocina por lote con manejo de fallos parciales
 * (D2), cancelación escalonada por tramo (Bloque 2: nuevo/recibido; Bloque
 * 3: en_preparacion/listo), entrega (`listo -> entregado`, acción del
 * garzón acá, nunca de la Vista de Cocina — decisión F) y anulación
 * completa de orden (`orders.cancel`, GERENTE/ADMIN).
 */
export function OrdenPosPage() {
  const { orderId } = useParams<{ orderId: string }>()
  const navigate = useNavigate()
  const { hasPermission } = useAuth()
  const toast = useToast()
  const catalog = useCatalog()
  const cashSession = useCashSession()
  const canManageItems = hasPermission('order_items.manage')
  const canCancelInProgress = hasPermission('order_items.cancel_in_progress')
  const canDeliver = hasPermission('order_items.deliver')
  const canCancelOrder = hasPermission('orders.cancel')
  const canCreatePayment = hasPermission('payments.create')
  const canCloseOrderPerm = hasPermission('orders.close')
  const canVoidServida = hasPermission('payments.void')
  const canVoidAfterClose = hasPermission('payments.void_after_close')
  const cashSessionId = cashSession.openSession?.id ?? null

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

  const [deliveringItemId, setDeliveringItemId] = useState<string | null>(null)

  const [cancelOrderOpen, setCancelOrderOpen] = useState(false)
  const [cancelingOrder, setCancelingOrder] = useState(false)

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

  async function handleConfirmCancelItem(payload: CancellationPayload) {
    if (!order || !cancelTarget) return
    setCancelingItem(true)
    try {
      await cancelOrderItem(order.id, cancelTarget.id, {
        cancellation_reason_id: payload.cancellationReasonId,
        cancelacion_detalle: payload.detalle,
        inventory_disposition: payload.inventoryDisposition,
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

  async function handleDeliverItem(item: OrderItemResponse) {
    if (!order) return
    setDeliveringItemId(item.id)
    try {
      await deliverItem(order.id, item.id)
      await fetchOrder()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo marcar el ítem como entregado.')
    } finally {
      setDeliveringItemId(null)
    }
  }

  async function handleConfirmCancelOrder(payload: CancellationPayload) {
    if (!order) return
    setCancelingOrder(true)
    try {
      await cancelOrder(order.id, {
        cancellation_reason_id: payload.cancellationReasonId,
        cancelacion_detalle: payload.detalle,
      })
      toast.success('Orden anulada.')
      navigate('/pos')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo anular la orden.')
      setCancelingOrder(false)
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

  // Card de Cobro (§7.3): visible si ya hay pagos que mostrar (para poder
  // anularlos aunque la orden haya avanzado de estado) o si todavía se
  // puede cobrar — no se muestra vacía sin nada accionable ni que mostrar.
  const showPaymentPanel = order.payments.length > 0 || (order.estado_servicio === 'servida' && canCreatePayment)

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

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader
              title="Orden"
              action={
                canCancelOrder &&
                !isCancelled && (
                  <Button type="button" variant="danger" size="sm" onClick={() => setCancelOrderOpen(true)}>
                    Anular orden
                  </Button>
                )
              }
            />
            <CardBody>
              <OrderPanel
                order={order}
                canManageItems={canManageItems}
                canCancelInProgress={canCancelInProgress}
                canDeliver={canDeliver}
                onCancelItem={setCancelTarget}
                cancelingItemId={cancelingItem ? cancelTarget?.id ?? null : null}
                onDeliverItem={(item) => void handleDeliverItem(item)}
                deliveringItemId={deliveringItemId}
                onSendToKitchen={() => void handleSendToKitchen()}
                sending={sending}
                sendResults={sendResults}
                onDismissResults={() => setSendResults(null)}
              />
            </CardBody>
          </Card>

          {showPaymentPanel && (
            <Card>
              <CardHeader title="Cobro" />
              <CardBody>
                <PaymentPanel
                  order={order}
                  canCreatePayment={canCreatePayment}
                  canCloseOrder={canCloseOrderPerm}
                  canVoidServida={canVoidServida}
                  canVoidAfterClose={canVoidAfterClose}
                  cashSessionId={cashSessionId}
                  onOrderChanged={() => void fetchOrder()}
                />
              </CardBody>
            </Card>
          )}
        </div>
      </div>

      <ProductPickerModal
        product={pickerProduct}
        onClose={() => setPickerProduct(null)}
        onConfirm={(selection) => pickerProduct && void handleAddItem(pickerProduct, selection)}
        submitting={addingItem}
      />

      <CancellationModal
        open={cancelTarget !== null}
        title="Cancelar ítem"
        confirmLabel="Confirmar cancelación"
        onClose={() => setCancelTarget(null)}
        onConfirm={(payload) => void handleConfirmCancelItem(payload)}
        submitting={cancelingItem}
        requiresInventoryDisposition={cancelTarget?.recipe_id != null}
      />

      <CancellationModal
        open={cancelOrderOpen}
        title="Anular orden"
        confirmLabel="Confirmar anulación"
        onClose={() => setCancelOrderOpen(false)}
        onConfirm={(payload) => void handleConfirmCancelOrder(payload)}
        submitting={cancelingOrder}
      />
    </div>
  )
}
