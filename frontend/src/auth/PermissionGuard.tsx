import type { ReactNode } from 'react'
import { useAuth } from './AuthContext'

interface PermissionGuardProps {
  /** Código exacto del catálogo de permisos del backend (ej. "products.manage"). */
  permission: string
  children: ReactNode
  /** Qué mostrar si el usuario no tiene el permiso. Por defecto, nada. */
  fallback?: ReactNode
}

/**
 * Oculta una acción/sección que el usuario no puede ejecutar. Es UX, no
 * seguridad: el backend vuelve a validar cada permiso en cada request
 * (ver core/security.py::require_permission) y es la única fuente de
 * verdad — este componente nunca reemplaza esa verificación.
 */
export function PermissionGuard({ permission, children, fallback = null }: PermissionGuardProps) {
  const { hasPermission } = useAuth()
  if (!hasPermission(permission)) return <>{fallback}</>
  return <>{children}</>
}
