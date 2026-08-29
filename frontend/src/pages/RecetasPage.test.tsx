import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type {
  IngredientResponse,
  Page,
  ProductResponse,
  RecipeResponse,
  UnitOfMeasureResponse,
} from '@/api/types'
import { RecetasPage } from './RecetasPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <RecetasPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const HAMBURGUESA: ProductResponse = {
  id: 'prod-1',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Hamburguesa Clásica',
  sku: 'HAMB-001',
  precio_venta: '4500',
  tiene_receta: true,
  requiere_preparacion: false,
  activo: true,
  disponible: true,
}
const COCA_COLA: ProductResponse = {
  id: 'prod-2',
  company_id: 'c1',
  category_id: 'cat-2',
  kitchen_station_id: null,
  nombre: 'Coca Cola',
  sku: '001',
  precio_venta: '1500',
  tiene_receta: false,
  requiere_preparacion: false,
  activo: true,
  disponible: true,
}

const UNIT_G: UnitOfMeasureResponse = { id: 'uom-1', company_id: 'c1', nombre: 'g', activo: true }
const PAN: IngredientResponse = { id: 'ing-1', company_id: 'c1', nombre: 'Pan de hamburguesa', unit_of_measure_id: 'uom-1', activo: true }

const RECETA_VIGENTE: RecipeResponse = {
  id: 'recipe-1',
  product_id: 'prod-1',
  version: 1,
  vigente_desde: '2026-08-01T10:00:00Z',
  vigente_hasta: null,
  rendimiento_porciones: 1,
  items: [
    {
      id: 'item-1',
      ingredient_id: 'ing-1',
      cantidad: '1.0000',
      unit_of_measure_id: 'uom-1',
      merma_pct: '0.0000',
      es_opcional: false,
      es_descontable: true,
    },
  ],
}

function mockBackend(initialRecipes: RecipeResponse[]) {
  const state = { recipes: [...initialRecipes] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/products' && method === 'GET') {
      const body: Page<ProductResponse> = { items: [HAMBURGUESA, COCA_COLA], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/ingredients' && method === 'GET') {
      const body: Page<IngredientResponse> = { items: [PAN], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/units-of-measure' && method === 'GET') {
      const body: Page<UnitOfMeasureResponse> = { items: [UNIT_G], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/recipes' && method === 'GET') {
      const incluirHistorial = url.searchParams.get('incluir_historial') === 'true'
      const productId = url.searchParams.get('product_id')
      const visible = state.recipes.filter(
        (r) => (incluirHistorial || r.vigente_hasta === null) && (!productId || r.product_id === productId),
      )
      const body: Page<RecipeResponse> = { items: visible, total: visible.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/recipes' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as {
        product_id: string
        rendimiento_porciones: number
        items: RecipeResponse['items']
      }
      const created: RecipeResponse = {
        id: `recipe-${state.recipes.length + 1}`,
        product_id: payload.product_id,
        version: 1,
        vigente_desde: '2026-08-29T10:00:00Z',
        vigente_hasta: null,
        rendimiento_porciones: payload.rendimiento_porciones,
        items: payload.items.map((item, index) => ({ ...item, id: `item-new-${index}` })),
      }
      state.recipes.push(created)
      return jsonResponse(created, 201)
    }
    const patchMatch = url.pathname.match(/^\/api\/v1\/recipes\/([^/]+)$/)
    if (patchMatch && method === 'PATCH') {
      const closedId = patchMatch[1]
      const closed = state.recipes.find((r) => r.id === closedId)!
      const payload = JSON.parse(String(init?.body)) as {
        rendimiento_porciones: number
        items: RecipeResponse['items']
      }
      state.recipes = state.recipes.map((r) =>
        r.id === closedId ? { ...r, vigente_hasta: '2026-08-29T12:00:00Z' } : r,
      )
      const newVersion: RecipeResponse = {
        id: `recipe-${state.recipes.length + 1}`,
        product_id: closed.product_id,
        version: closed.version + 1,
        vigente_desde: '2026-08-29T12:00:00Z',
        vigente_hasta: null,
        rendimiento_porciones: payload.rendimiento_porciones,
        items: payload.items.map((item, index) => ({ ...item, id: `item-v2-${index}` })),
      }
      state.recipes.push(newVersion)
      return jsonResponse(newVersion)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('RecetasPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('GERENTE/BODEGA (recipes.manage) ve el botón "Nueva receta" y "Editar"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([RECETA_VIGENTE])

    renderPage()

    await waitFor(() => expect(screen.getByRole('table')).toBeInTheDocument())
    const table = screen.getByRole('table')
    expect(within(table).getByText('Hamburguesa Clásica')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Nueva receta/ })).toBeInTheDocument()
    expect(within(table).getByRole('button', { name: 'Editar' })).toBeInTheDocument()
  })

  it('CAJERO/GARZÓN/COCINA (solo recipes.view) ve la lista pero no "Nueva receta" ni "Editar"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'recipes.view' })
    mockBackend([RECETA_VIGENTE])

    renderPage()

    await waitFor(() => expect(screen.getByRole('table')).toBeInTheDocument())
    const table = screen.getByRole('table')
    expect(within(table).getByText('Hamburguesa Clásica')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Nueva receta/ })).not.toBeInTheDocument()
    expect(within(table).queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
    // "Ver detalle" sigue disponible para cualquiera con acceso de solo lectura.
    expect(within(table).getByRole('button', { name: 'Ver detalle' })).toBeInTheDocument()
  })

  it('crea una receta nueva: producto + un recipe_item, refresca la lista', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nueva receta/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva receta/ }))
    await user.selectOptions(screen.getByLabelText('Producto'), 'prod-1')
    await user.clear(screen.getByLabelText('Rendimiento (porciones)'))
    await user.type(screen.getByLabelText('Rendimiento (porciones)'), '2')
    await user.selectOptions(screen.getByLabelText('Ingrediente 1'), 'ing-1')
    await user.type(screen.getByLabelText('Cantidad'), '1')
    await user.selectOptions(screen.getByLabelText('Unidad'), 'uom-1')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getByText('Receta creada correctamente.')).toBeInTheDocument())
    const table = screen.getByRole('table')
    expect(within(table).getByText('Hamburguesa Clásica')).toBeInTheDocument()
    expect(within(table).getByText('v1')).toBeInTheDocument()
  })

  it('no permite quitar la última fila de ingrediente (siempre queda al menos una)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nueva receta/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva receta/ }))
    // Con una sola fila, no hay botón "Quitar" — evita que la receta quede
    // sin ingredientes desde la propia UI (mismo invariante que exige el
    // backend: al menos 1 recipe_item).
    expect(screen.queryByRole('button', { name: 'Quitar' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Agregar ingrediente' }))
    expect(screen.getAllByRole('button', { name: 'Quitar' })).toHaveLength(2)
  })

  it('crear con un ingrediente incompleto muestra los errores de validación, sin llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nueva receta/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nueva receta/ }))
    await user.selectOptions(screen.getByLabelText('Producto'), 'prod-1')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Debe seleccionar un ingrediente')).toBeInTheDocument()
    expect(screen.getByText('Debe ser mayor a 0')).toBeInTheDocument()
    expect(screen.getByText('Debe seleccionar una unidad')).toBeInTheDocument()
  })

  it('editar una receta vigente muestra la advertencia de versionado ANTES de guardar, y solo confirma tras aceptar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([RECETA_VIGENTE])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('table')).toBeInTheDocument())

    await user.click(within(screen.getByRole('table')).getByRole('button', { name: 'Editar' }))
    await waitFor(() => expect(screen.getByLabelText('Cantidad')).toHaveValue(1))
    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '3')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    // La advertencia aparece ANTES de que se haya llamado al backend.
    const dialog = await screen.findByRole('dialog', { name: 'Crear nueva versión de la receta' })
    expect(
      within(dialog).getByText(
        'Esto creará una nueva versión de la receta; la versión anterior queda archivada, no se pierde.',
      ),
    ).toBeInTheDocument()
    expect(backend.recipes).toHaveLength(1)
    expect(backend.recipes[0]!.vigente_hasta).toBeNull()

    await user.click(within(dialog).getByRole('button', { name: 'Crear nueva versión' }))

    await waitFor(() =>
      expect(
        screen.getByText('Se creó una nueva versión de la receta. La anterior quedó archivada.'),
      ).toBeInTheDocument(),
    )
    expect(backend.recipes).toHaveLength(2)
    expect(backend.recipes.find((r) => r.id === 'recipe-1')?.vigente_hasta).not.toBeNull()
    expect(backend.recipes.find((r) => r.id !== 'recipe-1')?.vigente_hasta).toBeNull()
  })

  it('cancelar la advertencia de versionado no llama al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([RECETA_VIGENTE])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('table')).toBeInTheDocument())

    await user.click(within(screen.getByRole('table')).getByRole('button', { name: 'Editar' }))
    await waitFor(() => expect(screen.getByLabelText('Cantidad')).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    const dialog = await screen.findByRole('dialog', { name: 'Crear nueva versión de la receta' })
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))

    expect(screen.queryByRole('dialog', { name: 'Crear nueva versión de la receta' })).not.toBeInTheDocument()
    expect(backend.recipes).toHaveLength(1)
  })

  it('una versión histórica se abre en modo solo-lectura, sin botón Guardar', async () => {
    const historica: RecipeResponse = { ...RECETA_VIGENTE, vigente_hasta: '2026-08-15T00:00:00Z' }
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([historica])
    const user = userEvent.setup()

    renderPage()
    await user.click(screen.getByLabelText('Incluir versiones históricas'))
    await waitFor(() => expect(screen.getAllByText('Histórica')).toHaveLength(2))
    const table = screen.getByRole('table')

    // Sin botón "Editar" para una versión histórica.
    expect(within(table).queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()

    await user.click(within(table).getByRole('button', { name: 'Ver detalle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Receta (versión histórica, solo lectura)' })
    expect(within(dialog).getByRole('button', { name: 'Cerrar detalle' })).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Guardar' })).not.toBeInTheDocument()
  })
})
