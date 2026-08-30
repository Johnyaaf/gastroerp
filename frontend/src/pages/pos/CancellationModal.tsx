import { useEffect, useState } from 'react'
import { listCancellationReasons } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { Modal } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { LoadingState, ErrorState } from '@/components/ui/States'

export type InventoryDisposition = 'merma' | 'devolucion_venta'

export interface CancellationPayload {
  cancellationReasonId: string
  detalle: string | null
  /** `null` cuando el ítem nunca consumió inventario real (sin `recipe_id`)
   * — ver `requiresInventoryDisposition`. */
  inventoryDisposition: InventoryDisposition | null
}

interface CancellationModalProps {
  open: boolean
  title: string
  confirmLabel: string
  onClose: () => void
  onConfirm: (payload: CancellationPayload) => void
  submitting: boolean
  /**
   * 11_FRONTEND_MODULE_04_SPEC.md §E.7 (Bloque 3): true cuando el
   * `order_item` que se cancela tiene `recipe_id` no nulo — ya generó
   * consumo real de inventario (10_MODULE_04_SPEC.md §E.3). Agrega un paso
   * previo obligatorio (elegir Merma o Devolución) antes del motivo de
   * siempre. Con `false` (default), el modal se comporta exactamente igual
   * que antes de este bloque — nunca se activa para la anulación de orden
   * completa (`orders.cancel`): ese endpoint no acepta `inventory_disposition`
   * (verificado contra el OpenAPI real, `OrderCancelRequest` no tiene ese
   * campo — la cascada de cancelación de `cancel_order` en el backend no
   * reversa consumo, deuda técnica real reportada aparte, no se resuelve acá).
   */
  requiresInventoryDisposition?: boolean
}

type Step = 'disposition' | 'reason'

/**
 * Modal de motivo de cancelación, genérico (Bloque 3 de Módulo 02): el
 * mismo componente cubre las tres cancelaciones del módulo — ítem en
 * nuevo/recibido (`order_items.manage`, Bloque 2), ítem en
 * en_preparacion/listo (`order_items.cancel_in_progress`, Bloque 3) y
 * anulación completa de orden (`orders.cancel`, Bloque 3) — las tres
 * comparten el mismo contrato base: `cancellation_reason_id` obligatorio +
 * `cancelacion_detalle` opcional (§H).
 *
 * `requiresInventoryDisposition` (Módulo 04, Bloque 3) agrega un paso
 * PREVIO al motivo, solo para la cancelación de ítem — nunca silencioso:
 * el usuario debe elegir explícitamente antes de poder avanzar al motivo.
 */
export function CancellationModal({
  open,
  title,
  confirmLabel,
  onClose,
  onConfirm,
  submitting,
  requiresInventoryDisposition = false,
}: CancellationModalProps) {
  const reasonsResource = useApiResource(() => listCancellationReasons(), open)
  const [reasonId, setReasonId] = useState('')
  const [detalle, setDetalle] = useState('')
  const [disposition, setDisposition] = useState<InventoryDisposition | null>(null)
  const [step, setStep] = useState<Step>('reason')

  useEffect(() => {
    if (open) {
      setReasonId('')
      setDetalle('')
      setDisposition(null)
      setStep(requiresInventoryDisposition ? 'disposition' : 'reason')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (!open) return null

  const reasons = reasonsResource.data ?? []

  if (step === 'disposition') {
    return (
      <Modal open={open} onClose={onClose} title={title}>
        <div className="flex flex-col gap-4">
          <p className="text-sm text-gray-600">
            Este ítem ya generó consumo real de inventario. Elegí qué pasa con ese stock antes de continuar:
          </p>
          <div className="flex flex-col gap-2">
            <label className="flex items-start gap-3 rounded-md border border-gray-200 p-3 text-sm has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
              <input
                type="radio"
                name="inventory-disposition"
                value="merma"
                checked={disposition === 'merma'}
                onChange={() => setDisposition('merma')}
                className="mt-0.5 h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-600"
              />
              <span>
                <span className="block font-medium text-gray-900">Merma</span>
                <span className="block text-gray-500">El insumo se da por perdido — no vuelve al stock.</span>
              </span>
            </label>
            <label className="flex items-start gap-3 rounded-md border border-gray-200 p-3 text-sm has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
              <input
                type="radio"
                name="inventory-disposition"
                value="devolucion_venta"
                checked={disposition === 'devolucion_venta'}
                onChange={() => setDisposition('devolucion_venta')}
                className="mt-0.5 h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-600"
              />
              <span>
                <span className="block font-medium text-gray-900">Devolución</span>
                <span className="block text-gray-500">El insumo vuelve al stock (ajuste positivo).</span>
              </span>
            </label>
          </div>
          <div className="flex justify-end gap-2 border-t border-gray-200 pt-3">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="button" disabled={!disposition} onClick={() => setStep('reason')}>
              Siguiente
            </Button>
          </div>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button
            type="button"
            variant="secondary"
            onClick={requiresInventoryDisposition ? () => setStep('disposition') : onClose}
            disabled={submitting}
          >
            {requiresInventoryDisposition ? 'Atrás' : 'Volver'}
          </Button>
          <Button
            type="button"
            variant="danger"
            onClick={() =>
              reasonId &&
              onConfirm({ cancellationReasonId: reasonId, detalle: detalle.trim() || null, inventoryDisposition: disposition })
            }
            disabled={!reasonId || submitting}
            isLoading={submitting}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {reasonsResource.loading && <LoadingState label="Cargando motivos…" />}
      {reasonsResource.error && (
        <ErrorState description="No se pudieron cargar los motivos de cancelación." />
      )}
      {!reasonsResource.loading && !reasonsResource.error && (
        <div className="flex flex-col gap-4">
          <Select
            label="Motivo"
            value={reasonId}
            onChange={(event) => setReasonId(event.target.value)}
            options={[
              { value: '', label: 'Seleccioná un motivo' },
              ...reasons.map((reason) => ({ value: reason.id, label: reason.nombre })),
            ]}
          />
          <Input
            label="Detalle (opcional)"
            value={detalle}
            onChange={(event) => setDetalle(event.target.value)}
          />
        </div>
      )}
    </Modal>
  )
}
