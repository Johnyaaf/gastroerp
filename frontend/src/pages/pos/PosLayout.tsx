import { useState } from 'react'
import { ArrowLeft, LogOut } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { LocationSelector } from '@/location/LocationSelector'
import { CatalogProvider } from './CatalogContext'
import { CashSessionProvider, isPosUnlocked, useCashSession } from './CashSessionContext'
import { PosSessionGate } from './PosSessionGate'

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
 * `<CashSessionProvider>` (09_FRONTEND_MODULE_03_SPEC.md §1, §5, Bloque 1)
 * envuelve TODO `PosLayout` (header incluido, no solo `<main/>`) — el header
 * necesita saber si el POS está desbloqueado para ocultar "Mesas"/"Cocina"
 * mientras el gate bloquea (si no, quedan visibles y clickeables sin llevar
 * a ningún lado). `<PosSessionGate>` bloquea el `<Outlet/>` mismo hasta que
 * hay un turno de caja abierto en el local activo; `<CatalogProvider>` queda
 * DENTRO del gate a propósito: no tiene sentido pedir el catálogo de
 * productos si el POS todavía está bloqueado esperando la apertura de
 * turno. `isPosUnlocked` (mismo helper que usa el gate internamente) es la
 * única fuente de verdad de esa condición — el header nunca la recalcula
 * con su propia lógica.
 *
 * Navegación interna del modo POS (§D): "Mesas" siempre visible, "Cocina"
 * solo con `order_items.update_kitchen_status`, "Turno" (Bloque 3 de Caja,
 * §7.5/§7.6) solo con `cash_sessions.view` — los tres además ocultos
 * mientras el POS está bloqueado (Bloque 2 de Caja). El gate real de cada
 * ruta vive en `App.tsx` (`PermissionRoute`), acá solo se oculta el link.
 */
export function PosLayout() {
  return (
    <CashSessionProvider>
      <PosLayoutContent />
    </CashSessionProvider>
  )
}

function PosLayoutContent() {
  const { me, logout, hasPermission } = useAuth()
  const { selectedLocationId } = useActiveLocation()
  const cashSession = useCashSession()
  const navigate = useNavigate()
  const [loggingOut, setLoggingOut] = useState(false)
  const canSeeCocina = hasPermission('order_items.update_kitchen_status')
  const canSeeTurno = hasPermission('cash_sessions.view')
  const unlocked = isPosUnlocked(cashSession, selectedLocationId)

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
          {unlocked && (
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
          )}
          {unlocked && canSeeCocina && (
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
          {unlocked && canSeeTurno && (
            <NavLink
              to="/pos/turno"
              className={({ isActive }) =>
                `rounded-md px-3 py-1.5 text-sm font-medium ${
                  isActive ? 'bg-brand-50 text-brand-700' : 'text-gray-600 hover:bg-gray-100'
                }`
              }
            >
              Turno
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
        <PosSessionGate>
          <CatalogProvider>
            <Outlet />
          </CatalogProvider>
        </PosSessionGate>
      </main>
    </div>
  )
}
