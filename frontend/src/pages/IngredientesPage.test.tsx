import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { IngredientResponse, IngredientStockResponse, Page, UnitOfMeasureResponse } from '@/api/types'
import { IngredientesPage } from './IngredientesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(
    <ToastProvider>
      <IngredientesPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const KG: UnitOfMeasureResponse = { id: 'uom-1', company_id: 'c1', nombre: 'kg', activo: true }
const PAN: IngredientResponse = { id: 'ing-1', company_id: 'c1', nombre: 'Pan de hamburguesa', unit_of_measure_id: 'uom-1', activo: true }
const QUESO: IngredientResponse = { id: 'ing-2', company_id: 'c1', nombre: 'Queso cheddar', unit_of_measure_id: 'uom-1', activo: true }

const STOCK_CENTRO: IngredientStockResponse = {
  id: 'stock-1',
  ingredient_id: 'ing-1',
  location_id: 'loc-1',
  stock_actual: '-3.500',
  costo_promedio_ponderado: '1200.00',
  stock_minimo: '10.000',
}
const STOCK_NORTE: IngredientStockResponse = {
  id: 'stock-2',
  ingredient_id: 'ing-1',
  location_id: 'loc-2',
  stock_actual: '25.000',
  costo_promedio_ponderado: '1150.00',
  stock_minimo: '5.000',
}

function mockBackend(initialIngredients: IngredientResponse[], units: UnitOfMeasureResponse[] = [KG]) {
  const state = { items: [...initialIngredients] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/units-of-measure' && method === 'GET') {
      const body: Page<UnitOfMeasureResponse> = { items: units, total: units.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/ingredients' && method === 'GET') {
      const body: Page<IngredientResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/ingredients' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<IngredientResponse>
      const created: IngredientResponse = {
        id: `ing-${state.items.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        unit_of_measure_id: payload.unit_of_measure_id ?? '',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/ingredients\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }
    const stocksMatch = url.pathname.match(/^\/api\/v1\/ingredients\/([^/]+)\/stocks$/)
    if (stocksMatch && method === 'GET') {
      const body: Page<IngredientStockResponse> = { items: [STOCK_CENTRO, STOCK_NORTE], total: 2 }
      return jsonResponse(body)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('IngredientesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({
      locations: [
        { id: 'loc-1', nombre: 'Local Centro' },
        { id: 'loc-2', nombre: 'Local Norte' },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('ADMIN ve el botón "Nuevo" y resuelve el nombre de la unidad de medida', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PAN, QUESO])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))
    expect(screen.getAllByText('kg').length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: /Nuevo ingrediente/ })).toBeInTheDocument()
  })

  it('sin ingredients.manage no ve el botón "Nuevo" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'ingredients.view' })
    mockBackend([PAN])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nuevo ingrediente/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('crear un ingrediente: elige unidad de medida, envía el formulario y refresca', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PAN], [KG])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nuevo ingrediente/ }))
    await user.type(screen.getByLabelText('Nombre'), 'Tomate')
    await user.selectOptions(screen.getByLabelText('Unidad de medida'), 'uom-1')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('Tomate')).toHaveLength(2))
    expect(screen.getByText('Ingrediente creado correctamente.')).toBeInTheDocument()
  })

  it('crear sin seleccionar unidad de medida muestra el error de validación', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([], [KG])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nuevo ingrediente/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nuevo ingrediente/ }))
    await user.type(screen.getByLabelText('Nombre'), 'Tomate')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Debe seleccionar una unidad de medida')).toBeInTheDocument()
  })

  it('desactivar pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([PAN, QUESO])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar ingrediente' })
    expect(within(dialog).getByText(/¿Confirmas desactivar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 'ing-1')?.activo).toBe(false))
  })

  it('sin inventory.view no ve el botón "Ver stock"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'ingredients.view' })
    mockBackend([PAN])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: 'Ver stock' })).not.toBeInTheDocument()
  })

  it('"Ver stock" muestra el stock por local, resuelve el nombre del local y marca el stock negativo con una alerta visual', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'ingredients.view' || code === 'inventory.view' })
    mockBackend([PAN])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Pan de hamburguesa')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Ver stock' })[0]!)

    const dialog = await screen.findByRole('dialog', { name: 'Stock — Pan de hamburguesa' })
    expect(within(dialog).getAllByText('Local Centro')).toHaveLength(2)
    expect(within(dialog).getAllByText('Local Norte')).toHaveLength(2)

    // Stock negativo: mostrado tal cual (no oculto ni truncado en cero) + alerta visual clara.
    expect(within(dialog).getAllByText('-3.500')).toHaveLength(2)
    expect(within(dialog).getAllByText('Negativo')).toHaveLength(2)
    expect(within(dialog).getAllByText('25.000')).toHaveLength(2)

    // No hay ninguna acción de edición directa de stock_actual.
    expect(within(dialog).queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })
})
