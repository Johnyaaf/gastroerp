import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from './AuthContext'
import { FullPageLoader } from '@/components/ui/FullPageLoader'

/** Bloquea rutas que requieren sesión. Redirige a /login guardando el destino original. */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'initializing') return <FullPageLoader label="Cargando sesión…" />
  if (status === 'unauthenticated') {
    const from = `${location.pathname}${location.search}`
    return <Navigate to="/login" state={{ from }} replace />
  }
  return <>{children}</>
}

/**
 * Bloquea una ruta que requiere un permiso concreto (a diferencia de
 * PermissionGuard, que solo oculta UI). `permission` acepta un array para
 * exigir CUALQUIERA de los códigos listados (OR) — ej. el modo POS.
 */
export function PermissionRoute({
  permission,
  children,
}: {
  permission: string | string[]
  children: ReactNode
}) {
  const { hasAnyPermission } = useAuth()
  if (!hasAnyPermission(permission)) {
    return <Navigate to="/403" replace />
  }
  return <>{children}</>
}
