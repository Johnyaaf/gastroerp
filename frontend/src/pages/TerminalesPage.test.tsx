import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { LocationResponse, Page, PosTerminalResponse } from '@/api/types'
import { TerminalesPage } from './TerminalesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(
    <ToastProvider>
      <TerminalesPage />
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

const TERMINAL_1: PosTerminalResponse = {
  id: 't-1',
  location_id: 'loc-1',
  nombre: 'Terminal Caja 1',
  proveedor: 'Transbank',
  codigo_comercio: '12345',
  activo: true,
}

function mockBackend(initial: PosTerminalResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      return jsonResponse({ items: [LOCATION_CENTRO], total: 1 } satisfies Page<LocationResponse>)
    }
    if (url.pathname === '/api/v1/pos-terminals' && method === 'GET') {
      const body: Page<PosTerminalResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/pos-terminals' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<PosTerminalResponse>
      const created: PosTerminalResponse = {
        id: `t-${state.items.length + 1}`,
        location_id: payload.location_id ?? 'loc-1',
        nombre: payload.nombre ?? '',
        proveedor: payload.proveedor ?? null,
        codigo_comercio: payload.codigo_comercio ?? null,
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/pos-terminals\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('TerminalesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista terminales con local y proveedor', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([TERMINAL_1])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Terminal Caja 1')).toHaveLength(2))
    expect(screen.getAllByText('Local Centro')).toHaveLength(2)
    expect(screen.getAllByText('Transbank')).toHaveLength(2)
  })

  it('crear terminal: el selector de Local usa el local activo como valor por defecto, editable', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Todavía no hay terminales configuradas')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva terminal/ }))
    expect(screen.getByLabelText('Local')).toHaveValue('loc-1')

    await user.type(screen.getByLabelText('Nombre'), 'Terminal Caja 2')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.items.some((i) => i.nombre === 'Terminal Caja 2')).toBe(true))
  })

  it('desactivar pide confirmación (endpoint dedicado, no PATCH)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([TERMINAL_1])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Terminal Caja 1')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar terminal' })
    expect(within(dialog).getByText(/¿Confirmas desactivar la terminal/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 't-1')?.activo).toBe(false))
  })

  it('sin pos_terminals.manage no ve el botón "Nueva terminal" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'pos_terminals.view' })
    mockBackend([TERMINAL_1])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Terminal Caja 1')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva terminal/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })
})
