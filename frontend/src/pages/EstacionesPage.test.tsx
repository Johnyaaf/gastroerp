import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { KitchenStationResponse, LocationResponse, Page } from '@/api/types'
import { EstacionesPage } from './EstacionesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(
    <ToastProvider>
      <EstacionesPage />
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

const COCINA: KitchenStationResponse = { id: 'ks-1', location_id: 'loc-1', nombre: 'Cocina', activo: true }
const BARRA: KitchenStationResponse = { id: 'ks-2', location_id: 'loc-1', nombre: 'Barra', activo: true }

function mockBackend(initial: KitchenStationResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      const body: Page<LocationResponse> = { items: [LOCATION_CENTRO], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/kitchen-stations' && method === 'GET') {
      const body: Page<KitchenStationResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/kitchen-stations' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<KitchenStationResponse>
      const created: KitchenStationResponse = {
        id: `ks-${state.items.length + 1}`,
        location_id: payload.location_id ?? 'loc-1',
        nombre: payload.nombre ?? '',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const patchMatch = url.pathname.match(/^\/api\/v1\/kitchen-stations\/([^/]+)$/)
    if (patchMatch && method === 'PATCH') {
      const id = patchMatch[1]
      const payload = JSON.parse(String(init?.body)) as Partial<KitchenStationResponse>
      state.items = state.items.map((i) => (i.id === id ? { ...i, ...payload } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('EstacionesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista las estaciones filtradas por el local activo de LocationContext', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const fetchSpy = vi.fn()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      fetchSpy(String(input))
      const url = new URL(String(input))
      const method = init?.method ?? 'GET'
      if (url.pathname === '/api/v1/locations') return jsonResponse({ items: [LOCATION_CENTRO], total: 1 })
      if (url.pathname === '/api/v1/kitchen-stations' && method === 'GET') {
        expect(url.searchParams.get('location_id')).toBe('loc-1')
        return jsonResponse({ items: [COCINA, BARRA], total: 2 })
      }
      throw new Error('no mockeado')
    })

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Cocina')).toHaveLength(2))
    expect(screen.getAllByText('Barra')).toHaveLength(2)
    expect(fetchSpy).toHaveBeenCalled()
  })

  it('sin kitchen_stations.manage no ve el botón "Nueva estación" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'kitchen_stations.view' })
    mockBackend([COCINA])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Cocina')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva estación/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('crear una estación: usa el local activo como valor por defecto', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([COCINA])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Cocina')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nueva estación/ }))
    expect(screen.getByLabelText('Local')).toHaveValue('loc-1')

    await user.type(screen.getByLabelText('Nombre'), 'Despacho')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.items.some((i) => i.nombre === 'Despacho')).toBe(true))
  })

  it('desactivar/activar usa PATCH con `activo` (no hay endpoint dedicado)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([COCINA])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Cocina')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)

    await waitFor(() => expect(backend.items.find((i) => i.id === 'ks-1')?.activo).toBe(false))
    expect(await screen.findByText(/fue desactivada/)).toBeInTheDocument()
  })
})
