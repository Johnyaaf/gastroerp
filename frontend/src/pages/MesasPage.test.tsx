import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { LocationResponse, Page, TableResponse } from '@/api/types'
import { MesasPage } from './MesasPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(
    <ToastProvider>
      <MesasPage />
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

const MESA_1: TableResponse = {
  id: 'tbl-1',
  location_id: 'loc-1',
  numero: 1,
  nombre: 'Ventana',
  zona: 'Salón principal',
  capacidad: 4,
  posicion_x: null,
  posicion_y: null,
  estado: 'libre',
  activo: true,
}

function mockBackend(initial: TableResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      return jsonResponse({ items: [LOCATION_CENTRO], total: 1 } satisfies Page<LocationResponse>)
    }
    if (url.pathname === '/api/v1/tables' && method === 'GET') {
      const body: Page<TableResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/tables' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<TableResponse>
      const duplicate = state.items.some((i) => i.numero === payload.numero)
      if (duplicate) {
        return jsonResponse({ detail: 'Ya existe una mesa con ese número en este local' }, 422)
      }
      const created: TableResponse = {
        id: `tbl-${state.items.length + 1}`,
        location_id: payload.location_id ?? 'loc-1',
        numero: payload.numero ?? 0,
        nombre: payload.nombre ?? null,
        zona: payload.zona ?? null,
        capacidad: payload.capacidad ?? 1,
        posicion_x: null,
        posicion_y: null,
        estado: 'libre',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/tables\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }
    const activateMatch = url.pathname.match(/^\/api\/v1\/tables\/([^/]+)\/activate$/)
    if (activateMatch && method === 'POST') {
      const id = activateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: true } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('MesasPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista mesas filtradas por el local activo, mostrando estado operativo y estado activo por separado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input))
      const method = init?.method ?? 'GET'
      if (url.pathname === '/api/v1/locations') return jsonResponse({ items: [LOCATION_CENTRO], total: 1 })
      if (url.pathname === '/api/v1/tables' && method === 'GET') {
        expect(url.searchParams.get('location_id')).toBe('loc-1')
        return jsonResponse({ items: [MESA_1], total: 1 })
      }
      throw new Error('no mockeado')
    })

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Ventana')).toHaveLength(2))
    expect(screen.getAllByText('libre')).toHaveLength(2)
    expect(screen.getAllByText('Activo')).toHaveLength(2)
  })

  it('sin tables.manage no ve el botón "Nueva mesa" ni acciones de escritura', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'tables.view' })
    mockBackend([MESA_1])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Ventana')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva mesa/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('crear una mesa: usa el local activo por defecto y exige número y capacidad válida', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Todavía no hay mesas configuradas')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva mesa/ }))
    expect(screen.getByLabelText('Local')).toHaveValue('loc-1')

    await user.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('El número es obligatorio')).toBeInTheDocument()
    expect(screen.getByText('La capacidad debe ser mayor a 0')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Número'), '5')
    await user.type(screen.getByLabelText('Capacidad'), '4')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.items.some((i) => i.numero === 5)).toBe(true))
  })

  it('mesa con número duplicado en el local: el backend rechaza y el mensaje se mapea al campo Número', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([MESA_1])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ventana')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nueva mesa/ }))
    await user.type(screen.getByLabelText('Número'), '1')
    await user.type(screen.getByLabelText('Capacidad'), '2')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Ya existe una mesa con ese número en este local')).toBeInTheDocument()
  })

  it('desactivar pide confirmación; activar no', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([MESA_1])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ventana')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar mesa' })
    expect(within(dialog).getByText('¿Confirmas desactivar la mesa 1?')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 'tbl-1')?.activo).toBe(false))

    await user.click(screen.getAllByRole('button', { name: 'Activar' })[0]!)
    await waitFor(() => expect(backend.items.find((i) => i.id === 'tbl-1')?.activo).toBe(true))
    expect(screen.queryByRole('dialog', { name: 'Desactivar mesa' })).not.toBeInTheDocument()
  })
})
