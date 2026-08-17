import { useState } from 'react'
import { ArrowLeft, LogOut } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { LocationSelector } from '@/location/LocationSelector'
import { CatalogProvider } from './CatalogContext'

/**
 * Layout del modo POS (07_FRONTEND_MODULE_02_SPEC.md §D): pantalla completa
 * propia, sin el sidebar administrativo del Módulo 01 — la velocidad de
 * operación que requiere el POS es incompatible con la densidad de un panel
 * de configuración. Se monta en su propia rama de rutas en App.tsx (no
 * anidado bajo AppShell), con su propio `<LocationProvider>`.
 *
 * `<CatalogProvider>` (§J) vive acá, no en `OrdenPosPage`: el catálogo se
 * construye "una vez al entrar al modo POS", transversal a todas las
 * pantallas (Mesas, Detalle de Orden, Vista de Cocina), no solo a la del
 * detalle.
 *
 * Navegación interna del modo POS (§D): "Mesas" siempre visible, "Cocina"
 * solo con `order_items.update_kitchen_status` — el gate real de la ruta
 * vive en `App.tsx` (`PermissionRoute`), acá solo se oculta el link.
 */
export function PosLayout() {
  const { me, logout, hasPermission } = useAuth()
  const navigate = useNavigate()
  const [loggingOut, setLoggingOut] = useState(false)
  const canSeeCocina = hasPermission('order_items.update_kitchen_status')

  async function handleLogout() {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setLoggingOut(false)
    }
  }

  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-gray-50">
      <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-gray-200 bg-white px-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Salir del POS
          </button>
          <span className="hidden text-sm font-semibold text-gray-900 sm:inline">GastroERP POS</span>
        </div>

        <nav className="flex items-center gap-1">
          <NavLink
            to="/pos"
            end
            className={({ isActive }) =>
              `rounded-md px-3 py-1.5 text-sm font-medium ${
                isActive ? 'bg-brand-50 text-brand-700' : 'text-gray-600 hover:bg-gray-100'
              }`
            }
          >
            Mesas
          </NavLink>
          {canSeeCocina && (
            <NavLink
              to="/pos/cocina"
              className={({ isActive }) =>
                `rounded-md px-3 py-1.5 text-sm font-medium ${
                  isActive ? 'bg-brand-50 text-brand-700' : 'text-gray-600 hover:bg-gray-100'
                }`
              }
            >
              Cocina
            </NavLink>
          )}
        </nav>

        <div className="flex items-center gap-3">
          <LocationSelector />
          <span className="hidden text-sm text-gray-600 sm:inline">{me?.user.nombre}</span>
          <button
            type="button"
            onClick={handleLogout}
            disabled={loggingOut}
            aria-label="Cerrar sesión"
            className="rounded-md p-2 text-gray-500 hover:bg-gray-100 disabled:opacity-50"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto p-4 sm:p-6">
        <CatalogProvider>
          <Outlet />
        </CatalogProvider>
      </main>
    </div>
  )
}
