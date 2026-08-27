import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CashRegisterResponse, CashSessionResponse, Page } from '@/api/types'
import { PosLayout } from './PosLayout'

/**
 * Tests del gate de turno de caja (09_FRONTEND_MODULE_03_SPEC.md §6, §7.1,
 * Bloque 1) montado en `PosLayout`. El caso de "409 real por concurrencia
 * verdadera" vive aparte, sin mocks del cliente HTTP, en
 * `PosLayout.concurrency.test.tsx` — un mock de `fetch` no puede ejercitar
 * una condición de carrera real de Postgres (mismo criterio que
 * `MesasPosPage.concurrency.test.tsx`).
 */

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function PosContentStub() {
  return <p>contenido-del-pos-desbloqueado</p>
}

function renderLayout() {
  return render(
    <MemoryRouter initialEntries={['/pos']}>
      <ToastProvider>
        <Routes>
          <Route path="/pos" element={<PosLayout />}>
            <Route index element={<PosContentStub />} />
          </Route>
          <Route path="/cajas" element={<p>pantalla-de-cajas</p>} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const CASH_REGISTER_1: CashRegisterResponse = {
  id: 'cr-1',
  company_id: 'c1',
  location_id: 'loc-1',
  nombre: 'Caja Principal',
  activo: true,
}

function makeOpenSession(overrides: Partial<CashSessionResponse> = {}): CashSessionResponse {
  return {
    id: 'cs-1',
    cash_register_id: 'cr-1',
    usuario_apertura_id: 'user-cajero',
    fondo_inicial: '20000.00',
    abierta_en: '2026-08-27T12:00:00Z',
    cerrada_en: null,
    usuario_cierre_id: null,
    efectivo_esperado: null,
    efectivo_contado: null,
    diferencia: null,
    estado: 'abierta',
    ...overrides,
  }
}

function mockBackend(opts: { registers?: CashRegisterResponse[]; openSessions?: CashSessionResponse[] }) {
  const state = { registers: opts.registers ?? [], openSessions: opts.openSessions ?? [] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/cash-sessions' && method === 'GET') {
      const body: Page<CashSessionResponse> = { items: state.openSessions, total: state.openSessions.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/cash-registers' && method === 'GET') {
      const body: Page<CashRegisterResponse> = { items: state.registers, total: state.registers.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/cash-sessions' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as { cash_register_id: string; fondo_inicial: string }
      const alreadyOpen = state.openSessions.some((s) => s.cash_register_id === payload.cash_register_id)
      if (alreadyOpen) {
        return jsonResponse({ detail: 'Ya hay un turno abierto en esta caja' }, 409)
      }
      const created = makeOpenSession({
        id: 'cs-nueva',
        cash_register_id: payload.cash_register_id,
        fondo_inicial: payload.fondo_inicial,
      })
      state.openSessions.push(created)
      return jsonResponse(created, 201)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('PosLayout — gate de turno de caja', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1', locations: [] })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  function authWithPermissions(codes: string[]) {
    return {
      me: { user: { nombre: 'Usuaria de prueba' } },
      logout: vi.fn(),
      hasPermission: (code: string) => codes.includes(code),
    }
  }

  it('turno ya abierto: el POS se muestra directo, sin pantalla de apertura, con los links Mesas/Cocina visibles', async () => {
    mockUseAuth.mockReturnValue(
      authWithPermissions(['cash_sessions.open', 'cash_sessions.view', 'order_items.update_kitchen_status']),
    )
    mockBackend({ registers: [CASH_REGISTER_1], openSessions: [makeOpenSession()] })

    renderLayout()

    await waitFor(() => expect(screen.getByText('contenido-del-pos-desbloqueado')).toBeInTheDocument())
    expect(screen.queryByText('Abrir turno de caja')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Mesas' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Cocina' })).toBeInTheDocument()
  })

  it('sin turno abierto (bloqueado): los links Mesas/Cocina no están en el DOM, aunque el usuario tenga permiso de Cocina', async () => {
    mockUseAuth.mockReturnValue(
      authWithPermissions([
        'cash_sessions.open',
        'cash_sessions.view',
        'cash_registers.manage',
        'order_items.update_kitchen_status',
      ]),
    )
    mockBackend({ registers: [], openSessions: [] })

    renderLayout()

    await waitFor(() => expect(screen.getByText('No existen cajas configuradas')).toBeInTheDocument())
    expect(screen.queryByRole('link', { name: 'Mesas' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Cocina' })).not.toBeInTheDocument()
  })

  it('sin turno abierto y sin cajas configuradas: con cash_registers.manage ve el CTA "Crear caja"', async () => {
    mockUseAuth.mockReturnValue(
      authWithPermissions(['cash_sessions.open', 'cash_sessions.view', 'cash_registers.manage']),
    )
    mockBackend({ registers: [], openSessions: [] })

    renderLayout()

    await waitFor(() => expect(screen.getByText('No existen cajas configuradas')).toBeInTheDocument())
    const cta = screen.getByRole('button', { name: 'Crear caja' })
    await userEvent.setup().click(cta)
    await waitFor(() => expect(screen.getByText('pantalla-de-cajas')).toBeInTheDocument())
  })

  it('sin turno abierto y sin cajas configuradas: sin cash_registers.manage no ve el CTA', async () => {
    mockUseAuth.mockReturnValue(authWithPermissions(['cash_sessions.open', 'cash_sessions.view']))
    mockBackend({ registers: [], openSessions: [] })

    renderLayout()

    await waitFor(() => expect(screen.getByText('No existen cajas configuradas')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Crear caja' })).not.toBeInTheDocument()
  })

  it('sin turno abierto, con cajas: abre turno con el formulario, desbloquea el POS y recién ahí aparece el link Mesas', async () => {
    mockUseAuth.mockReturnValue(authWithPermissions(['cash_sessions.open', 'cash_sessions.view']))
    const backend = mockBackend({ registers: [CASH_REGISTER_1], openSessions: [] })
    const user = userEvent.setup()

    renderLayout()

    await waitFor(() => expect(screen.getByText('Abrir turno de caja')).toBeInTheDocument())
    expect(screen.getByLabelText('Caja')).toHaveValue('cr-1')
    expect(screen.queryByRole('link', { name: 'Mesas' })).not.toBeInTheDocument()

    await user.clear(screen.getByLabelText('Fondo inicial'))
    await user.type(screen.getByLabelText('Fondo inicial'), '15000')
    await user.click(screen.getByRole('button', { name: 'Abrir turno' }))

    await waitFor(() => expect(screen.getByText('contenido-del-pos-desbloqueado')).toBeInTheDocument())
    expect(backend.openSessions.some((s) => s.fondo_inicial === '15000')).toBe(true)
    expect(screen.getByRole('link', { name: 'Mesas' })).toBeInTheDocument()
  })

  it('409 al abrir (otro dispositivo ganó la carrera): muestra el detail real y refresca hasta desbloquear', async () => {
    mockUseAuth.mockReturnValue(authWithPermissions(['cash_sessions.open', 'cash_sessions.view']))
    const backend = mockBackend({ registers: [CASH_REGISTER_1], openSessions: [] })
    const user = userEvent.setup()

    renderLayout()
    await waitFor(() => expect(screen.getByText('Abrir turno de caja')).toBeInTheDocument())

    // Otro dispositivo abre el turno de la misma caja justo antes de nuestro submit.
    backend.openSessions.push(makeOpenSession({ id: 'cs-otro-dispositivo' }))

    await user.click(screen.getByRole('button', { name: 'Abrir turno' }))

    await waitFor(() => expect(screen.getByText('Ya hay un turno abierto en esta caja')).toBeInTheDocument())
    await waitFor(() => expect(screen.getByText('contenido-del-pos-desbloqueado')).toBeInTheDocument())
  })

  it('GARZÓN (cash_sessions.view sin .open) con turno ya abierto por otro usuario: ve el POS desbloqueado, no el formulario', async () => {
    mockUseAuth.mockReturnValue(authWithPermissions(['cash_sessions.view', 'payments.create', 'orders.close']))
    mockBackend({ registers: [CASH_REGISTER_1], openSessions: [makeOpenSession()] })

    renderLayout()

    await waitFor(() => expect(screen.getByText('contenido-del-pos-desbloqueado')).toBeInTheDocument())
    expect(screen.queryByText('Abrir turno de caja')).not.toBeInTheDocument()
  })

  it('GARZÓN (cash_sessions.view sin .open) sin ningún turno abierto: ve el mensaje de espera, no un formulario', async () => {
    mockUseAuth.mockReturnValue(authWithPermissions(['cash_sessions.view', 'payments.create', 'orders.close']))
    mockBackend({ registers: [CASH_REGISTER_1], openSessions: [] })

    renderLayout()

    await waitFor(() =>
      expect(screen.getByText('Todavía no hay un turno de caja abierto')).toBeInTheDocument(),
    )
    expect(screen.queryByText('Abrir turno de caja')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Caja')).not.toBeInTheDocument()
    expect(screen.queryByText('contenido-del-pos-desbloqueado')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Mesas' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Cocina' })).not.toBeInTheDocument()
  })
})
