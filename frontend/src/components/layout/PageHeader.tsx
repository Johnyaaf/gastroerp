import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: string
  /** Botón primario ("Nuevo X") u otra acción de cabecera — 05_FRONTEND_MODULE_01_SPEC.md §2.0/§6. */
  action?: ReactNode
}

/** Encabezado consistente para toda pantalla (título + descripción opcional + acción primaria). */
export function PageHeader({ title, description, action }: PageHeaderProps) {
  return (
    <div className="mb-6 flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">{title}</h1>
        {description && <p className="mt-1 text-sm text-gray-500">{description}</p>}
      </div>
      {action}
    </div>
  )
}
