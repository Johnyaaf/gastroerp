import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { ApiError } from '@/api/client'
import { listPaymentMethods, registerPayment } from '@/api/resources'
import type { PaymentResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { Modal } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { LoadingState, ErrorState } from '@/components/ui/States'

interface PaymentModalProps {
  open: boolean
  orderId: string
  cashSessionId: string
  /** Saldo pendiente actual (calculado por `PaymentPanel` desde datos del
   * servidor, §7.3) — se usa solo como valor inicial editable del campo
   * monto, nunca se envía ni se confía como autoridad de cuadre. */
  saldoPendiente: string
  onClose: () => void
  onRegistered: () => void
}

/**
 * Formulario de registro de pago (09_FRONTEND_MODULE_03_SPEC.md §7.3):
 * un solo submit a `POST /orders/{id}/payments` con los 4 campos
 * confirmados (`cash_session_id`, `payment_method_id`, `monto_recibido`,
 * `propina`) — sin terminal/número de operación/código de autorización
 * (fuera de alcance de este bloque). El vuelto SOLO se muestra si el
 * backend lo devuelve (`PaymentResponse.vuelto`) — nunca calculado acá.
 */
export function PaymentModal({
  open,
  orderId,
  cashSessionId,
  saldoPendiente,
  onClose,
  onRegistered,
}: PaymentModalProps) {
  const methodsResource = useApiResource(() => listPaymentMethods({ limit: 200 }), open)
  const methods = useMemo(
    () => (methodsResource.data?.items ?? []).filter((m) => m.activo),
    [methodsResource.data],
  )

  const [paymentMethodId, setPaymentMethodId] = useState('')
  const [monto, setMonto] = useState('')
  const [propina, setPropina] = useState('0')
  const [montoError, setMontoError] = useState<string | undefined>(undefined)
  const [propinaError, setPropinaError] = useState<string | undefined>(undefined)
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<PaymentResponse | null>(null)

  useEffect(() => {
    if (!open) return
    setPaymentMethodId('')
    setMonto(saldoPendiente)
    setPropina('0')
    setMontoError(undefined)
    setPropinaError(undefined)
    setFormError(null)
    setResult(null)
    // Solo al abrir — reeditar `saldoPendiente` mientras el modal ya está
    // abierto (ej. un refetch de fondo) no debe pisarle el monto al cajero.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (!paymentMethodId && methods.length > 0) setPaymentMethodId(methods[0]!.id)
  }, [methods, paymentMethodId])

  if (!open) return null

  const selectedMethod = methods.find((m) => m.id === paymentMethodId)
  const esEfectivo = selectedMethod?.tipo === 'efectivo'

  function handleClose() {
    if (submitting) return
    onClose()
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const montoNum = Number(monto)
    if (!monto.trim() || !Number.isFinite(montoNum) || montoNum <= 0) {
      setMontoError('El monto debe ser mayor a 0')
      return
    }
    setMontoError(undefined)

    const propinaValue = propina.trim() || '0'
    const propinaNum = Number(propinaValue)
    if (!Number.isFinite(propinaNum) || propinaNum < 0) {
      setPropinaError('La propina no puede ser negativa')
      return
    }
    setPropinaError(undefined)

    if (!paymentMethodId) {
      setFormError('Selecciona un medio de pago.')
      return
    }

    setSubmitting(true)
    try {
      const payment = await registerPayment(orderId, {
        cash_session_id: cashSessionId,
        payment_method_id: paymentMethodId,
        monto_recibido: monto.trim(),
        propina: propinaValue,
      })
      onRegistered()
      if (esEfectivo && payment.vuelto && Number(payment.vuelto) > 0) {
        setResult(payment)
      } else {
        onClose()
      }
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'No se pudo registrar el pago. Intenta nuevamente.')
    } finally {
      setSubmitting(false)
    }
  }

  if (result) {
    return (
      <Modal open={open} onClose={onClose} title="Pago registrado" footer={<Button type="button" onClick={onClose}>Listo</Button>}>
        <div className="flex flex-col gap-2 text-sm">
          <p className="text-gray-700">Pago registrado correctamente.</p>
          <p className="text-lg font-semibold text-gray-900">Vuelto a entregar: ${result.vuelto}</p>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Registrar pago"
      footer={
        <>
          <Button type="button" variant="secondary" onClick={handleClose} disabled={submitting}>
            Cancelar
          </Button>
          <Button type="submit" form="payment-modal-form" isLoading={submitting}>
            Registrar pago
          </Button>
        </>
      }
    >
      {methodsResource.loading && <LoadingState label="Cargando medios de pago…" />}
      {methodsResource.error && <ErrorState description="No se pudieron cargar los medios de pago." />}
      {!methodsResource.loading && !methodsResource.error && (
        <form id="payment-modal-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Select
            label="Medio de pago"
            value={paymentMethodId}
            onChange={(event) => setPaymentMethodId(event.target.value)}
            disabled={submitting}
            options={methods.map((m) => ({ value: m.id, label: m.nombre }))}
          />
          <Input
            label={esEfectivo ? 'Monto recibido' : 'Monto'}
            type="number"
            min="0.01"
            step="0.01"
            value={monto}
            onChange={(event) => setMonto(event.target.value)}
            error={montoError}
            disabled={submitting}
            required
          />
          <Input
            label="Propina"
            type="number"
            min="0"
            step="0.01"
            value={propina}
            onChange={(event) => setPropina(event.target.value)}
            error={propinaError}
            disabled={submitting}
            hint="Independiente de la venta — no afecta el cuadre."
          />
          {formError && (
            <p role="alert" className="text-sm text-red-600">
              {formError}
            </p>
          )}
        </form>
      )}
    </Modal>
  )
}
