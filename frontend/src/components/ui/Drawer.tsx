import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'

interface DrawerProps {
  open: boolean
  onClose: () => void
  children: ReactNode
  side?: 'left' | 'right'
  /**
   * Opcional: cuando se omite, el drawer no dibuja su propio header (caso
   * del menú de navegación mobile, que trae su propia cabecera dentro de
   * `children`). Cuando se define, el drawer sirve como el patrón de
   * formulario lateral de 05_FRONTEND_MODULE_01_SPEC.md §2.0/§2.8
   * (categorías, estaciones, medios de pago, variantes de producto).
   */
  title?: string
  /** Fila de acciones fija al pie (ej. "Cancelar" / "Guardar"). */
  footer?: ReactNode
}

export function Drawer({ open, onClose, children, side = 'left', title, footer }: DrawerProps) {
  if (!open) return null

  return createPortal(
    <div className="fixed inset-0 z-40 flex">
      <div className="fixed inset-0 bg-gray-900/40" aria-hidden="true" onClick={onClose} />
      <div
        role={title ? 'dialog' : undefined}
        aria-modal={title ? true : undefined}
        aria-label={title}
        className={`relative z-10 flex h-full w-64 flex-col bg-white shadow-xl sm:w-80 ${
          side === 'left' ? '' : 'ml-auto'
        }`}
      >
        {title && (
          <div className="flex items-center justify-between border-b border-gray-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
            <button
              type="button"
              onClick={onClose}
              aria-label="Cerrar"
              className="rounded-md p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        <div className="flex-1 overflow-y-auto">{children}</div>

        {footer && (
          <div className="flex justify-end gap-2 border-t border-gray-200 px-4 py-3">{footer}</div>
        )}
      </div>
    </div>,
    document.body,
  )
}
