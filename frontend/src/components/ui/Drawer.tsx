import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

interface DrawerProps {
  open: boolean
  onClose: () => void
  children: ReactNode
  side?: 'left' | 'right'
}

/** Panel lateral usado para la navegación en mobile (sidebar colapsado). */
export function Drawer({ open, onClose, children, side = 'left' }: DrawerProps) {
  if (!open) return null

  return createPortal(
    <div className="fixed inset-0 z-40 flex md:hidden">
      <div className="fixed inset-0 bg-gray-900/40" aria-hidden="true" onClick={onClose} />
      <div
        className={`relative z-10 flex h-full w-64 flex-col bg-white shadow-xl ${
          side === 'left' ? '' : 'ml-auto'
        }`}
      >
        {children}
      </div>
    </div>,
    document.body,
  )
}
