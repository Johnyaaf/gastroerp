import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CashRegisterResponse, LocationResponse, Page } from '@/api/types'
import { CajasPage } from './CajasPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(
    <ToastProvider>
      <CajasPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const LOCATION_CENTRO: LocationResponse = {
  id: 'loc-1',
  company_id: 'c1',
  nombre: 'Local Centro',
  direccion: null,
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}

const CASH_REGISTER_1: CashRegisterResponse = {
  id: 'cr-1',
  company_id: 'c1',
  location_id: 'loc-1',
  nombre: 'Caja Principal',
  activo: true,
}

function mockBackend(initial: CashRegisterResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      return jsonResponse({ items: [LOCATION_CENTRO], total: 1 } satisfies Page<LocationResponse>)
    }
    if (url.pathname === '/api/v1/cash-registers' && method === 'GET') {
      const body: Page<CashRegisterResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/cash-registers' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<CashRegisterResponse>
      const created: CashRegisterResponse = {
        id: `cr-${state.items.length + 1}`,
        company_id: 'c1',
        location_id: payload.location_id ?? 'loc-1',
        nombre: payload.nombre ?? '',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/cash-registers\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('CajasPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista cajas con local y estado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([CASH_REGISTER_1])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja Principal')).toHaveLength(2))
    expect(screen.getAllByText('Local Centro')).toHaveLength(2)
  })

  it('crear caja: el selector de Local usa el local activo como valor por defecto, editable, sin fondo inicial', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Todavía no hay cajas configuradas')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva caja/ }))
    expect(screen.getByLabelText('Local')).toHaveValue('loc-1')
    expect(screen.queryByLabelText(/fondo inicial/i)).not.toBeInTheDocument()

    await user.type(screen.getByLabelText('Nombre'), 'Caja Barra')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.items.some((i) => i.nombre === 'Caja Barra')).toBe(true))
  })

  it('desactivar pide confirmación (endpoint dedicado, no PATCH)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([CASH_REGISTER_1])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Caja Principal')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar caja' })
    expect(within(dialog).getByText(/¿Confirmas desactivar la caja/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 'cr-1')?.activo).toBe(false))
  })

  it('sin cash_registers.manage no ve el botón "Nueva caja" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'cash_registers.view' })
    mockBackend([CASH_REGISTER_1])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja Principal')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva caja/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('empresa sin ninguna caja configurada muestra el estado vacío con CTA (primera caja, gap real confirmado en backend)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderPage()

    await waitFor(() => expect(screen.getByText('Todavía no hay cajas configuradas')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Crear la primera' })).toBeInTheDocument()
  })
})
