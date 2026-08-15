import type { ReactNode } from 'react'
import { Modal } from './Modal'
import { Button } from './Button'

interface ConfirmDialogProps {
  open: boolean
  title: string
  description?: string
  confirmLabel?: string
  cancelLabel?: string
  /** 'danger' para desactivar/eliminar; 'primary' para acciones de alto impacto no destructivas (ej. guardar permisos, §2.6). */
  tone?: 'danger' | 'primary'
  isLoading?: boolean
  onConfirm: () => void
  onCancel: () => void
  /** Contenido extra entre la descripción y los botones (ej. el campo de nueva contraseña en "Resetear contraseña", §2.5). */
  children?: ReactNode
}

/**
 * Diálogo de confirmación estándar (05_FRONTEND_MODULE_01_SPEC.md §2.0,
 * §2.6): toda acción de desactivar y el guardado de cambios de permisos de
 * rol pasan por aquí antes de ejecutarse. Reutiliza el focus-trap y el
 * cierre con Escape de `Modal`.
 */
export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirmar',
  cancelLabel = 'Cancelar',
  tone = 'danger',
  isLoading = false,
  onConfirm,
  onCancel,
  children,
}: ConfirmDialogProps) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      footer={
        <>
          <Button type="button" variant="secondary" onClick={onCancel} disabled={isLoading}>
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant={tone === 'danger' ? 'danger' : 'primary'}
            onClick={onConfirm}
            isLoading={isLoading}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {description && <p className="text-sm text-gray-600">{description}</p>}
      {children && <div className={description ? 'mt-3' : undefined}>{children}</div>}
    </Modal>
  )
}
