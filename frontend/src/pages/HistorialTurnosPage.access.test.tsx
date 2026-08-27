import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { PermissionRoute } from '@/auth/ProtectedRoute'
import { Sidebar } from '@/components/layout/Sidebar'
import { HistorialTurnosPage } from './HistorialTurnosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

/**
 * Fix puntual post-Bloque 3 (09_FRONTEND_MODULE_03_SPEC.md §7.7): confirma
 * con evidencia real que CAJERO alcanza "Historial de turnos" — ver el
 * razonamiento completo en `components/layout/navigation.ts`. Subconjunto
 * REAL del preset de CAJERO
 * (`backend/gastroerp/domain/permissions/catalog.py`,
 * `ROLE_PERMISSION_PRESETS["CAJERO"]`): incluye `cash_sessions.view`, pero
 * NINGUNO de los permisos exclusivos de las pantallas de "Configuración"
 * (`company.manage`, `locations.view`, `users.view`, `roles.view`) — así
 * se prueba el contraste real, no solo que el permiso que nos interesa
 * pasa el filtro.
 */
const CAJERO_PERMISSIONS = [
  'categories.view',
  'tables.view',
  'kitchen_stations.view',
  'payment_methods.view',
  'pos_terminals.view',
  'products.view',
  'modifier_groups.view',
  'orders.create',
  'orders.view',
  'order_items.manage',
  'order_items.deliver',
  'cash_registers.view',
  'cash_sessions.open',
  'cash_sessions.close',
  'cash_sessions.view',
  'cash_sessions.manage_movements',
  'payments.create',
  'orders.close',
]

function mockCajero() {
  mockUseAuth.mockReturnValue({
    hasPermission: (code: string) => CAJERO_PERMISSIONS.includes(code),
    hasAnyPermission: (codes: string | string[]) =>
      (Array.isArray(codes) ? codes : [codes]).some((code) => CAJERO_PERMISSIONS.includes(code)),
  })
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

describe('Historial de turnos — alcanzable por CAJERO', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('CAJERO ve el ítem "Turnos" en el sidebar, pero no los de Configuración (Empresa/Locales/Usuarios/Roles)', () => {
    mockCajero()

    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>,
    )

    expect(screen.getByRole('link', { name: 'Turnos' })).toHaveAttribute('href', '/turnos')
    expect(screen.queryByRole('link', { name: 'Empresa' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Locales' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Roles y permisos' })).not.toBeInTheDocument()
  })

  it('CAJERO puede navegar a /turnos y ver la pantalla real (no un redirect a /403)', async () => {
    mockCajero()
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/cash-registers') return jsonResponse({ items: [], total: 0 })
      if (url.pathname === '/api/v1/cash-sessions') return jsonResponse({ items: [], total: 0 })
      throw new Error(`Ruta no mockeada: ${url.pathname}`)
    })

    render(
      <MemoryRouter initialEntries={['/turnos']}>
        <Routes>
          <Route path="/403" element={<p>Prohibido</p>} />
          <Route
            path="/turnos"
            element={
              <PermissionRoute permission="cash_sessions.view">
                <HistorialTurnosPage />
              </PermissionRoute>
            }
          />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Historial de turnos de caja del local activo.')).toBeInTheDocument()
    expect(screen.queryByText('Prohibido')).not.toBeInTheDocument()
  })
})
