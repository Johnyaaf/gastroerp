import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { LocationResponse, Page } from '@/api/types'
import { LocalesPage } from './LocalesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <LocalesPage />
    </ToastProvider>,
  )
}

/** Fake mínimo del backend real: responde según método + ruta, mantiene estado en memoria. */
function mockBackend(initialLocations: LocationResponse[]) {
  const state = { locations: [...initialLocations] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const json = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      const activoParam = url.searchParams.get('activo')
      const filtered =
        activoParam === null
          ? state.locations
          : state.locations.filter((l) => l.activo === (activoParam === 'true'))
      const body: Page<LocationResponse> = { items: filtered, total: filtered.length }
      return json(body)
    }

    if (url.pathname === '/api/v1/locations' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<LocationResponse>
      const created: LocationResponse = {
        id: `loc-${state.locations.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        direccion: payload.direccion ?? null,
        moneda: payload.moneda ?? 'CLP',
        zona_horaria: payload.zona_horaria ?? 'America/Santiago',
        activo: true,
      }
      state.locations.push(created)
      return json(created, 201)
    }

    const deactivateMatch = url.pathname.match(/^\/api\/v1\/locations\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      const activeCount = state.locations.filter((l) => l.activo).length
      const target = state.locations.find((l) => l.id === id)
      if (target?.activo && activeCount <= 1) {
        return json({ detail: 'Debe existir al menos un local activo' }, 422)
      }
      state.locations = state.locations.map((l) => (l.id === id ? { ...l, activo: false } : l))
      return json(state.locations.find((l) => l.id === id))
    }

    const activateMatch = url.pathname.match(/^\/api\/v1\/locations\/([^/]+)\/activate$/)
    if (activateMatch && method === 'POST') {
      const id = activateMatch[1]
      state.locations = state.locations.map((l) => (l.id === id ? { ...l, activo: true } : l))
      return json(state.locations.find((l) => l.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

const SUCURSAL_CENTRO: LocationResponse = {
  id: 'loc-1',
  company_id: 'c1',
  nombre: 'Sucursal Centro',
  direccion: 'Av. Siempre Viva 123',
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}

const SUCURSAL_NORTE: LocationResponse = {
  id: 'loc-2',
  company_id: 'c1',
  nombre: 'Sucursal Norte',
  direccion: null,
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}

describe('LocalesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('ADMIN ve el botón "Nuevo local" y las acciones Editar/Desactivar por fila', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([SUCURSAL_CENTRO, SUCURSAL_NORTE])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))
    expect(screen.getByRole('button', { name: /Nuevo local/ })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Editar' }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('button', { name: 'Desactivar' }).length).toBeGreaterThan(0)
  })

  it('GERENTE (solo locations.view) no ve "Nuevo local" ni acciones de escritura', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'locations.view' })
    mockBackend([SUCURSAL_CENTRO, SUCURSAL_NORTE])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nuevo local/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Desactivar' })).not.toBeInTheDocument()
  })

  it('deshabilita "Desactivar" con tooltip cuando es el único local activo', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const inactiveNorte: LocationResponse = { ...SUCURSAL_NORTE, activo: false }
    mockBackend([SUCURSAL_CENTRO, inactiveNorte])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))

    const disabledButtons = screen.getAllByRole('button', { name: 'Desactivar' }).filter((btn) => {
      const el = btn as HTMLButtonElement
      return el.disabled
    })
    expect(disabledButtons.length).toBeGreaterThan(0)
    const tooltipHost = disabledButtons[0]!.closest('span')
    expect(tooltipHost).toHaveAttribute('title', 'No puedes desactivar el único local activo de la empresa.')

    // El local inactivo, en cambio, tiene "Activar" habilitado.
    expect(screen.getAllByRole('button', { name: 'Activar' }).length).toBeGreaterThan(0)
  })

  it('crear un local: abre el Drawer, envía el formulario, refresca la tabla y muestra un toast', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([SUCURSAL_CENTRO])
    const user = userEvent.setup()

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nuevo local/ }))
    expect(screen.getByRole('dialog', { name: 'Nuevo local' })).toBeInTheDocument()

    await user.type(screen.getByLabelText('Nombre'), 'Sucursal Sur')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('Sucursal Sur')).toHaveLength(2))
    expect(screen.getByText('Local creado correctamente.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Nuevo local' })).not.toBeInTheDocument()
  })

  it('el formulario de creación exige un nombre antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([SUCURSAL_CENTRO])
    const user = userEvent.setup()

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))
    await user.click(screen.getByRole('button', { name: /Nuevo local/ }))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('El nombre es obligatorio')).toBeInTheDocument()
    expect(backend.locations).toHaveLength(1)
  })

  it('desactivar: pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([SUCURSAL_CENTRO, SUCURSAL_NORTE])
    const user = userEvent.setup()

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))

    const [firstDesactivar] = screen.getAllByRole('button', { name: 'Desactivar' })
    await user.click(firstDesactivar!)

    const dialog = await screen.findByRole('dialog', { name: 'Desactivar local' })
    expect(within(dialog).getByText(/¿Confirmas desactivar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.locations.find((l) => l.id === 'loc-1')?.activo).toBe(false))
    expect(await screen.findByText(/fue desactivado/)).toBeInTheDocument()
  })

  it('el filtro Estado pide al backend solo los locales activos/inactivos (server-side, no client-side)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const inactiveNorte: LocationResponse = { ...SUCURSAL_NORTE, activo: false }
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    mockBackend([SUCURSAL_CENTRO, inactiveNorte])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))
    expect(screen.getAllByText('Sucursal Norte')).toHaveLength(2)

    await user.selectOptions(screen.getByLabelText('Estado'), 'true')

    await waitFor(() => expect(screen.queryByText('Sucursal Norte')).not.toBeInTheDocument())
    expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2)

    const lastCall = fetchSpy.mock.calls.at(-1)!
    const lastUrl = new URL(String(lastCall[0]))
    expect(lastUrl.searchParams.get('activo')).toBe('true')

    await user.selectOptions(screen.getByLabelText('Estado'), 'false')

    await waitFor(() => expect(screen.queryByText('Sucursal Centro')).not.toBeInTheDocument())
    expect(screen.getAllByText('Sucursal Norte')).toHaveLength(2)
  })

  it('el filtro Estado sin coincidencias muestra un mensaje distinto al de "sin locales" y sin CTA de crear', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([SUCURSAL_CENTRO, SUCURSAL_NORTE])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Sucursal Centro')).toHaveLength(2))

    await user.selectOptions(screen.getByLabelText('Estado'), 'false')

    expect(await screen.findByText('Ningún local coincide con el filtro de estado')).toBeInTheDocument()
    expect(screen.queryByText('Crear el primero')).not.toBeInTheDocument()
  })
})
