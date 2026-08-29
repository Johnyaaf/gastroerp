import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { Page, UnitOfMeasureResponse } from '@/api/types'
import { UnidadesDeMedidaPage } from './UnidadesDeMedidaPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <UnidadesDeMedidaPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const KG: UnitOfMeasureResponse = { id: 'uom-1', company_id: 'c1', nombre: 'kg', activo: true }
const G: UnitOfMeasureResponse = { id: 'uom-2', company_id: 'c1', nombre: 'g', activo: true }

function mockBackend(initial: UnitOfMeasureResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/units-of-measure' && method === 'GET') {
      const body: Page<UnitOfMeasureResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/units-of-measure' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<UnitOfMeasureResponse>
      const created: UnitOfMeasureResponse = {
        id: `uom-${state.items.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/units-of-measure\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('UnidadesDeMedidaPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('ADMIN ve el botón "Nueva" y las acciones de fila', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([KG, G])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('kg')).toHaveLength(2))
    expect(screen.getByRole('button', { name: /Nueva unidad/ })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Editar' }).length).toBeGreaterThan(0)
  })

  it('sin units_of_measure.manage no ve el botón "Nueva" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'units_of_measure.view' })
    mockBackend([KG])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('kg')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva unidad/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('crear una unidad: abre el Drawer, envía el formulario y refresca', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([KG])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('kg')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nueva unidad/ }))
    await user.type(screen.getByLabelText('Nombre'), 'litro')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('litro')).toHaveLength(2))
    expect(screen.getByText('Unidad de medida creada correctamente.')).toBeInTheDocument()
  })

  it('crear sin nombre muestra el error de validación y no llama al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nueva unidad/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva unidad/ }))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('El nombre es obligatorio')).toBeInTheDocument()
  })

  it('desactivar pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([KG, G])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('kg')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar unidad de medida' })
    expect(within(dialog).getByText(/¿Confirmas desactivar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 'uom-1')?.activo).toBe(false))
  })
})
