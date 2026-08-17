import { useEffect, useState } from 'react'
import { listCancellationReasons } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { Modal } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { LoadingState, ErrorState } from '@/components/ui/States'

export interface CancelItemPayload {
  cancellationReasonId: string
  detalle: string | null
}

interface CancelItemModalProps {
  open: boolean
  onClose: () => void
  onConfirm: (payload: CancelItemPayload) => void
  submitting: boolean
}

/**
 * Cancelación de ítem en tramo nuevo/recibido (`order_items.manage`) —
 * la cancelación en en_preparacion/listo (`order_items.cancel_in_progress`)
 * es Bloque 3, no se construye acá. Motivo obligatorio, mismo patrón que
 * `POST /orders/{id}/cancel` (§H).
 */
export function CancelItemModal({ open, onClose, onConfirm, submitting }: CancelItemModalProps) {
  const reasonsResource = useApiResource(() => listCancellationReasons(), open)
  const [reasonId, setReasonId] = useState('')
  const [detalle, setDetalle] = useState('')

  useEffect(() => {
    if (open) {
      setReasonId('')
      setDetalle('')
    }
  }, [open])

  if (!open) return null

  const reasons = reasonsResource.data ?? []

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Cancelar ítem"
      footer={
        <>
          <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
            Volver
          </Button>
          <Button
            type="button"
            variant="danger"
            onClick={() => reasonId && onConfirm({ cancellationReasonId: reasonId, detalle: detalle.trim() || null })}
            disabled={!reasonId || submitting}
            isLoading={submitting}
          >
            Confirmar cancelación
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
