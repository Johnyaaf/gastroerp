import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { IngredientResponse, Page, ProductResponse, RecipeResponse, UnitOfMeasureResponse } from '@/api/types'
import { ProductoRecetaTab } from './ProductoRecetaTab'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const PRODUCT_SIN_RECETA: ProductResponse = {
  id: 'p-1',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Hamburguesa',
  sku: 'HAMB-001',
  precio_venta: '4500',
  tiene_receta: false,
  requiere_preparacion: false,
  activo: true,
  disponible: true,
}
const PRODUCT_CON_RECETA: ProductResponse = { ...PRODUCT_SIN_RECETA, tiene_receta: true }

const UNIT_G: UnitOfMeasureResponse = { id: 'uom-1', company_id: 'c1', nombre: 'g', activo: true }
const PAN: IngredientResponse = { id: 'ing-1', company_id: 'c1', nombre: 'Pan de hamburguesa', unit_of_measure_id: 'uom-1', activo: true }

const RECETA_VIGENTE: RecipeResponse = {
  id: 'recipe-1',
  product_id: 'p-1',
  version: 2,
  vigente_desde: '2026-08-01T10:00:00Z',
  vigente_hasta: null,
  rendimiento_porciones: 1,
  items: [
    {
      id: 'item-1',
      ingredient_id: 'ing-1',
      cantidad: '1.0000',
      unit_of_measure_id: 'uom-1',
      merma_pct: '0.0500',
      es_opcional: false,
      es_descontable: true,
    },
  ],
}

function renderTab(product: ProductResponse, onProductUpdated: () => void = () => {}) {
  return render(
    <ToastProvider>
      <ProductoRecetaTab product={product} onProductUpdated={onProductUpdated} />
    </ToastProvider>,
  )
}

function mockBackend(recipes: RecipeResponse[], productPatchResponse: ProductResponse = PRODUCT_CON_RECETA) {
  const state = { recipes: [...recipes], patchedTieneReceta: false as boolean }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/ingredients' && method === 'GET') {
      return jsonResponse({ items: [PAN], total: 1 } satisfies Page<IngredientResponse>)
    }
    if (url.pathname === '/api/v1/units-of-measure' && method === 'GET') {
      return jsonResponse({ items: [UNIT_G], total: 1 } satisfies Page<UnitOfMeasureResponse>)
    }
    if (url.pathname === '/api/v1/recipes' && method === 'GET') {
      const productId = url.searchParams.get('product_id')
      const visible = state.recipes.filter((r) => !productId || r.product_id === productId)
      return jsonResponse({ items: visible, total: visible.length } satisfies Page<RecipeResponse>)
    }
    if (url.pathname === '/api/v1/recipes' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as {
        product_id: string
        rendimiento_porciones: number
        items: RecipeResponse['items']
      }
      const created: RecipeResponse = {
        id: 'recipe-new',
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
    if (url.pathname === '/api/v1/products/p-1' && method === 'PATCH') {
      const payload = JSON.parse(String(init?.body)) as { tiene_receta?: boolean }
      if (payload.tiene_receta) state.patchedTieneReceta = true
      return jsonResponse(productPatchResponse)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ProductoRecetaTab', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('tiene_receta=false: muestra el estado vacío con acción de activar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderTab(PRODUCT_SIN_RECETA)

    expect(await screen.findByText('Este producto no tiene receta activada')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Activar receta' })).toBeInTheDocument()
  })

  it('activar receta SIN ninguna versión cargada advierte explícitamente ANTES de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([])
    const user = userEvent.setup()

    renderTab(PRODUCT_SIN_RECETA)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Activar receta' })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Activar receta' }))

    const dialog = await screen.findByRole('dialog', { name: 'Activar receta sin ninguna versión cargada' })
    expect(
      within(dialog).getByText(/NO podrá venderse \(el envío a comanda se rechaza\)/),
    ).toBeInTheDocument()
    // La advertencia aparece ANTES de llamar al backend.
    expect(backend.patchedTieneReceta).toBe(false)

    await user.click(within(dialog).getByRole('button', { name: 'Activar de todos modos' }))

    await waitFor(() => expect(backend.patchedTieneReceta).toBe(true))
  })

  it('activar receta CON una versión ya cargada no muestra advertencia, activa directo', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([RECETA_VIGENTE])
    const user = userEvent.setup()

    renderTab(PRODUCT_SIN_RECETA)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Activar receta' })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Activar receta' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await waitFor(() => expect(backend.patchedTieneReceta).toBe(true))
  })

  it('sin products.manage no ve el botón "Activar receta"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'recipes.view' })
    mockBackend([])

    renderTab(PRODUCT_SIN_RECETA)

    await waitFor(() => expect(screen.getByText('Este producto no tiene receta activada')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Activar receta' })).not.toBeInTheDocument()
  })

  it('tiene_receta=true con receta vigente: muestra versión, rendimiento e ingredientes resueltos', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([RECETA_VIGENTE])

    renderTab(PRODUCT_CON_RECETA)

    expect(await screen.findByText('Versión vigente: v2')).toBeInTheDocument()
    expect(screen.getByText('1 porción')).toBeInTheDocument()
    expect(screen.getByText('Pan de hamburguesa')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Editar receta' })).toBeInTheDocument()
  })

  it('tiene_receta=true SIN ninguna versión cargada: estado vacío distinto, con acción "Cargar receta"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderTab(PRODUCT_CON_RECETA)

    expect(await screen.findByText('Receta activada, pero sin ninguna versión cargada')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cargar receta' })).toBeInTheDocument()
  })

  it('sin recipes.manage no ve "Editar receta"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.manage' })
    mockBackend([RECETA_VIGENTE])

    renderTab(PRODUCT_CON_RECETA)

    await waitFor(() => expect(screen.getByText('Versión vigente: v2')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Editar receta' })).not.toBeInTheDocument()
  })

  it('editar la receta vigente desde el tab abre el mismo flujo con advertencia de versionado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([RECETA_VIGENTE])
    const user = userEvent.setup()

    renderTab(PRODUCT_CON_RECETA)
    await waitFor(() => expect(screen.getByText('Versión vigente: v2')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Editar receta' }))
    await waitFor(() => expect(screen.getByLabelText('Cantidad')).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    const dialog = await screen.findByRole('dialog', { name: 'Crear nueva versión de la receta' })
    expect(
      within(dialog).getByText(
        'Esto creará una nueva versión de la receta; la versión anterior queda archivada, no se pierde.',
      ),
    ).toBeInTheDocument()
    expect(backend.recipes).toHaveLength(1)
  })
})
