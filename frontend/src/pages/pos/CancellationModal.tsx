import { useEffect, useState } from 'react'
import { listCancellationReasons } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { Modal } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { LoadingState, ErrorState } from '@/components/ui/States'

export interface CancellationPayload {
  cancellationReasonId: string
  detalle: string | null
}

interface CancellationModalProps {
  open: boolean
  title: string
  confirmLabel: string
  onClose: () => void
  onConfirm: (payload: CancellationPayload) => void
  submitting: boolean
}

/**
 * Modal de motivo de cancelación, genérico (Bloque 3): el mismo componente
 * cubre las tres cancelaciones del módulo — ítem en nuevo/recibido
 * (`order_items.manage`, Bloque 2), ítem en en_preparacion/listo
 * (`order_items.cancel_in_progress`, Bloque 3) y anulación completa de
 * orden (`orders.cancel`, Bloque 3) — las tres comparten exactamente el
 * mismo contrato: `cancellation_reason_id` obligatorio + `cancelacion_detalle`
 * opcional (§H). El caller decide a qué endpoint pegarle según qué target
 * tiene guardado al abrir el modal.
 */
export function CancellationModal({
  open,
  title,
  confirmLabel,
  onClose,
  onConfirm,
  submitting,
}: CancellationModalProps) {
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
      title={title}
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
