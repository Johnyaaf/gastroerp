import { useMemo, useState } from 'react'
import { ApiError } from '@/api/client'
import { closeOrder, listPaymentMethods, voidPayment } from '@/api/resources'
import type { OrderDetailResponse, PaymentResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/States'
import { subtractMoney, sumMoney } from '@/lib/money'
import { PaymentModal } from './PaymentModal'
import { CancellationModal, type CancellationPayload } from './CancellationModal'

/** Espejo client-side de `application/cash/payments.py::void_payment`
 * (mismo criterio ya usado en `OrderPanel.tsx::requiredCancelPermission`):
 * el frontend solo oculta/deshabilita, el backend sigue siendo la única
 * fuente de verdad real y responde 403 igual si algo se cuela. */
function canVoidPayment(estadoServicio: string, canVoidServida: boolean, canVoidAfterClose: boolean): boolean {
  if (estadoServicio === 'cerrada') return canVoidAfterClose
  if (estadoServicio === 'servida') return canVoidServida
  return false
}

interface PaymentPanelProps {
  order: OrderDetailResponse
  canCreatePayment: boolean
  canCloseOrder: boolean
  canVoidServida: boolean
  canVoidAfterClose: boolean
  cashSessionId: string | null
  onOrderChanged: () => void
}

/**
 * Panel de cobro (09_FRONTEND_MODULE_03_SPEC.md §7.3/§7.4, Bloque 2):
 * total de venta, pagos registrados y saldo pendiente calculados
 * client-side SOLO como valor informativo (nunca autoridad — el backend
 * es quien decide si un cobro/cierre procede, §L "ninguna operación
 * optimista"); propina mostrada separada, nunca sumada al cuadre.
 * "Cobrar" abre `PaymentModal`; "Cerrar orden" solo se habilita cuando el
 * saldo calculado da exactamente $0, pero la decisión real la toma
 * `POST /orders/{id}/close` (422 con el detail real si no cuadra).
 */
export function PaymentPanel({
  order,
  canCreatePayment,
  canCloseOrder,
  canVoidServida,
  canVoidAfterClose,
  cashSessionId,
  onOrderChanged,
}: PaymentPanelProps) {
  const toast = useToast()
  const methodsResource = useApiResource(() => listPaymentMethods({ limit: 200 }), true)
  const methodNameById = useMemo(
    () => new Map((methodsResource.data?.items ?? []).map((m) => [m.id, m.nombre])),
    [methodsResource.data],
  )

  const activePayments = order.payments.filter((p) => !p.anulado)
  const pagosRegistrados = sumMoney(activePayments.map((p) => p.monto))
  const saldoPendiente = subtractMoney(order.total, pagosRegistrados)
  const saldoCero = Number(saldoPendiente) === 0

  const [paymentModalOpen, setPaymentModalOpen] = useState(false)
  const [voidTarget, setVoidTarget] = useState<PaymentResponse | null>(null)
  const [voiding, setVoiding] = useState(false)
  const [closing, setClosing] = useState(false)
  const [closeError, setCloseError] = useState<string | null>(null)

  // Saldo $0 -> el backend rechaza cualquier pago nuevo ("La orden ya está
  // totalmente pagada", §F.3) — ocultar "Cobrar" evita un submit que
  // siempre falla, no es una regla de negocio nueva, es la misma ya cerrada.
  const puedeAbrirCobro =
    canCreatePayment && cashSessionId !== null && order.estado_servicio === 'servida' && !saldoCero

  async function handleConfirmVoid(payload: CancellationPayload) {
    if (!voidTarget) return
    setVoiding(true)
    try {
      await voidPayment(order.id, voidTarget.id, {
        cancellation_reason_id: payload.cancellationReasonId,
        cancelacion_detalle: payload.detalle,
      })
      toast.success('Pago anulado.')
      setVoidTarget(null)
      onOrderChanged()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo anular el pago.')
    } finally {
      setVoiding(false)
    }
  }

  async function handleCloseOrder() {
    setCloseError(null)
    setClosing(true)
    try {
      await closeOrder(order.id)
      toast.success('Orden cerrada.')
      onOrderChanged()
    } catch (err) {
      // §9 del spec: el detail del 422 de cuadre no exacto se muestra tal
      // cual llega ("Faltan $X…"/"Hay un excedente de $X…"), sin parsearlo.
      setCloseError(err instanceof ApiError ? err.message : 'No se pudo cerrar la orden.')
    } finally {
      setClosing(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1 text-sm">
        <SummaryRow label="Venta" value={order.total} />
        <SummaryRow label="Pagos registrados" value={pagosRegistrados} />
        <SummaryRow label="Saldo pendiente" value={saldoPendiente} emphasis />
        <div className="mt-1 border-t border-gray-100 pt-1">
          <SummaryRow label="Propina (informativo, no afecta el cuadre)" value={order.propina_total} muted />
        </div>
      </div>

      {order.payments.length === 0 ? (
        <EmptyState
          title="Todavía no hay pagos registrados"
          description={puedeAbrirCobro ? 'Registrá el primero con "Cobrar".' : undefined}
        />
      ) : (
        <ul className="flex flex-col divide-y divide-gray-100">
          {order.payments.map((payment) => (
            <PaymentRow
              key={payment.id}
              payment={payment}
              medioNombre={methodNameById.get(payment.payment_method_id) ?? '—'}
              canVoid={
                !payment.anulado && canVoidPayment(order.estado_servicio, canVoidServida, canVoidAfterClose)
              }
              onVoid={() => setVoidTarget(payment)}
            />
          ))}
        </ul>
      )}

      {puedeAbrirCobro && (
        <Button type="button" onClick={() => setPaymentModalOpen(true)}>
          Cobrar
        </Button>
      )}

      {canCloseOrder && order.estado_servicio === 'servida' && (
        <Button
          type="button"
          variant="secondary"
          onClick={() => void handleCloseOrder()}
          disabled={!saldoCero}
          isLoading={closing}
        >
          Cerrar orden
        </Button>
      )}
      {closeError && (
        <p role="alert" className="text-sm text-red-600">
          {closeError}
        </p>
      )}

      <PaymentModal
        open={paymentModalOpen}
        orderId={order.id}
        cashSessionId={cashSessionId ?? ''}
        saldoPendiente={saldoPendiente}
        onClose={() => setPaymentModalOpen(false)}
        onRegistered={onOrderChanged}
      />

      <CancellationModal
        open={voidTarget !== null}
        title="Anular pago"
        confirmLabel="Confirmar anulación"
        onClose={() => setVoidTarget(null)}
        onConfirm={(payload) => void handleConfirmVoid(payload)}
        submitting={voiding}
      />
    </div>
  )
}

function SummaryRow({
  label,
  value,
  emphasis,
  muted,
}: {
  label: string
  value: string
  emphasis?: boolean
  muted?: boolean
}) {
  return (
    <div
      className={`flex items-center justify-between gap-4 ${
        emphasis ? 'font-semibold text-gray-900' : muted ? 'text-gray-500' : 'text-gray-700'
      }`}
    >
      <span>{label}</span>
      <span>${value}</span>
    </div>
  )
}

function PaymentRow({
  payment,
  medioNombre,
  canVoid,
  onVoid,
}: {
  payment: PaymentResponse
  medioNombre: string
  canVoid: boolean
  onVoid: () => void
}) {
  return (
    <li className="flex items-start justify-between gap-4 py-3 text-sm">
      <div className="min-w-0">
        <p className="font-medium text-gray-900">{medioNombre}</p>
        <p className="text-xs text-gray-500">
          ${payment.monto}
          {Number(payment.propina) > 0 && ` + $${payment.propina} propina`}
        </p>
        {payment.vuelto && Number(payment.vuelto) > 0 && (
          <p className="text-xs text-gray-500">Vuelto: ${payment.vuelto}</p>
        )}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5">
        <Badge tone={payment.anulado ? 'danger' : 'success'}>{payment.anulado ? 'Anulado' : 'Activo'}</Badge>
        {canVoid && (
          <Button type="button" variant="ghost" size="sm" onClick={onVoid}>
            Anular
          </Button>
        )}
      </div>
    </li>
  )
}
