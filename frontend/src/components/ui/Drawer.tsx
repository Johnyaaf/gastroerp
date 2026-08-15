import { useEffect, useRef, type ReactNode } from 'react'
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

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * Drawer lateral con focus-trap real (05_FRONTEND_MODULE_01_SPEC.md §11: "foco
 * atrapado dentro de modales/drawers", ambos) — mismo comportamiento que
 * `Modal`: al abrir, mueve el foco dentro del panel; Tab/Shift+Tab quedan
 * atrapados entre el primer y el último elemento enfocable; al cerrar, el
 * foco vuelve exactamente a donde estaba antes de abrir el drawer. Aplica
 * incluso sin `title` (caso del menú de navegación mobile), ya que sigue
 * siendo un panel superpuesto que debe atrapar el foco.
 */
export function Drawer({ open, onClose, children, side = 'left', title, footer }: DrawerProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  // Ver el comentario equivalente en Modal.tsx: `onClose` suele llegar como
  // closure inline no memoizada, así que el efecto solo depende de `open` y
  // lee siempre la versión más reciente desde un ref — de lo contrario se
  // re-ejecuta en cada re-render del padre (ej. cada tecla escrita en un
  // input del drawer), devuelve el foco al primer elemento enfocable a
  // mitad de tipeo, y si esa tecla es un espacio sobre un <button> enfocado,
  // el navegador dispara un click que cierra el drawer solo.
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  })

  useEffect(() => {
    if (!open) return

    const panelEl = panelRef.current
    const previouslyFocused = document.activeElement as HTMLElement | null

    const getFocusable = (): HTMLElement[] =>
      panelEl ? Array.from(panelEl.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)) : []

    const initialFocusTarget = getFocusable()[0] ?? panelEl
    initialFocusTarget?.focus()

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onCloseRef.current()
        return
      }
      if (event.key !== 'Tab') return

      const focusable = getFocusable()
      if (focusable.length === 0) {
        event.preventDefault()
        return
      }

      const first = focusable[0]
      const last = focusable[focusable.length - 1]

      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last?.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first?.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      previouslyFocused?.focus()
    }
  }, [open])

  if (!open) return null

  return createPortal(
    <div className="fixed inset-0 z-40 flex">
      <div className="fixed inset-0 bg-gray-900/40" aria-hidden="true" onClick={onClose} />
      <div
        ref={panelRef}
        role={title ? 'dialog' : undefined}
        aria-modal={title ? true : undefined}
        aria-label={title}
        tabIndex={-1}
        className={`relative z-10 flex h-full w-64 flex-col bg-white shadow-xl outline-none sm:w-80 ${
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
