import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { KitchenStationResponse, Page, ProductVariantResponse, RecipeResponse } from '@/api/types'
import { ProductoVariantesTab } from './ProductoVariantesTab'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderTab() {
  return render(
    <ToastProvider>
      <ProductoVariantesTab productId="p-1" />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const VARIANTE_GRANDE: ProductVariantResponse = {
  id: 'v-1',
  product_id: 'p-1',
  nombre: 'Grande',
  precio_venta_override: '2500',
  sku: null,
  kitchen_station_id: null,
  recipe_id: null,
  activo: true,
}

// Receta VIGENTE del producto p-1 (el que edita este tab) — debe aparecer
// en el selector. `RECETA_OTRO_PRODUCTO` pertenece a p-2 — NUNCA debe
// aparecer como opción (11_FRONTEND_MODULE_04_SPEC.md §E.4: "el frontend no
// debe ni ofrecer una opción que sabe que va a fallar").
const RECETA_PROPIA: RecipeResponse = {
  id: 'recipe-own',
  product_id: 'p-1',
  version: 1,
  vigente_desde: '2026-08-01T00:00:00Z',
  vigente_hasta: null,
  rendimiento_porciones: 1,
  items: [],
}
const RECETA_OTRO_PRODUCTO: RecipeResponse = {
  id: 'recipe-other',
  product_id: 'p-2',
  version: 1,
  vigente_desde: '2026-08-01T00:00:00Z',
  vigente_hasta: null,
  rendimiento_porciones: 1,
  items: [],
}

function mockBackend(initial: ProductVariantResponse[], recipes: RecipeResponse[] = [RECETA_PROPIA]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/kitchen-stations') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<KitchenStationResponse>)
    }
    if (url.pathname === '/api/v1/recipes' && method === 'GET') {
      // Simula el filtro real server-side `product_id` — nunca devuelve
      // recetas de otro producto para este tab (mismo criterio que el
      // backend real, ya verificado).
      const productId = url.searchParams.get('product_id')
      const visible = recipes.filter((r) => !productId || r.product_id === productId)
      return jsonResponse({ items: visible, total: visible.length } satisfies Page<RecipeResponse>)
    }
    if (url.pathname === '/api/v1/products/p-1/variants' && method === 'GET') {
      return jsonResponse({ items: state.items, total: state.items.length } satisfies Page<ProductVariantResponse>)
    }
    if (url.pathname === '/api/v1/products/p-1/variants' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<ProductVariantResponse>
      const duplicate = state.items.some((i) => i.nombre === payload.nombre)
      if (duplicate) {
        return jsonResponse({ detail: 'Ya existe una variante con ese nombre en este producto' }, 422)
      }
      const created: ProductVariantResponse = {
        id: `v-${state.items.length + 1}`,
        product_id: 'p-1',
        nombre: payload.nombre ?? '',
        precio_venta_override: payload.precio_venta_override ?? null,
        sku: payload.sku ?? null,
        kitchen_station_id: payload.kitchen_station_id ?? null,
        recipe_id: null,
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const patchMatch = url.pathname.match(/^\/api\/v1\/products\/p-1\/variants\/([^/]+)$/)
    if (patchMatch && method === 'PATCH') {
      const id = patchMatch[1]
      const payload = JSON.parse(String(init?.body)) as Partial<ProductVariantResponse>
      state.items = state.items.map((i) => (i.id === id ? { ...i, ...payload } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }
    const deleteMatch = url.pathname.match(/^\/api\/v1\/products\/p-1\/variants\/([^/]+)$/)
    if (deleteMatch && method === 'DELETE') {
      const id = deleteMatch[1]
      state.items = state.items.filter((i) => i.id !== id)
      return new Response(null, { status: 204 })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ProductoVariantesTab', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista variantes con precio override', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([VARIANTE_GRANDE])

    renderTab()

    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))
    expect(screen.getAllByText('$2500')).toHaveLength(2)
  })

  it('sin variantes muestra el estado vacío específico', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderTab()

    expect(await screen.findByText('Este producto todavía no tiene variantes')).toBeInTheDocument()
  })

  it('crear una variante con nombre duplicado: el backend rechaza y se refleja en el campo Nombre', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([VARIANTE_GRANDE])
    const user = userEvent.setup()

    renderTab()
    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nueva variante/ }))
    await user.type(screen.getByLabelText('Nombre'), 'Grande')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(
      await screen.findByText('Ya existe una variante con ese nombre en este producto'),
    ).toBeInTheDocument()
  })

  it('eliminar variante pide confirmación explícita de que es permanente', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([VARIANTE_GRANDE])
    const user = userEvent.setup()

    renderTab()
    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Eliminar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Eliminar variante' })
    expect(within(dialog).getByText(/es permanente y no se puede deshacer/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Eliminar' }))

    await waitFor(() => expect(backend.items).toHaveLength(0))
  })

  it('sin products.manage no ve "Nueva variante" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.view' })
    mockBackend([VARIANTE_GRANDE])

    renderTab()

    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nueva variante/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  // --------------------------------------------------------------------
  // Override de receta por variante (11_FRONTEND_MODULE_04_SPEC.md §E.4,
  // Bloque 2)
  // --------------------------------------------------------------------

  it('el selector de receta override NUNCA lista una receta de otro producto', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([VARIANTE_GRANDE], [RECETA_PROPIA, RECETA_OTRO_PRODUCTO])
    const user = userEvent.setup()

    renderTab()
    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Editar' })[0]!)
    const select = await screen.findByLabelText('Receta override')

    // La receta propia (p-1) sí aparece como opción.
    expect(within(select).getByRole('option', { name: 'v1 (vigente)' })).toBeInTheDocument()
    // Ninguna opción del selector corresponde a la receta de p-2 — se
    // confirma iterando TODAS las opciones reales del <select>, no solo que
    // el submit la rechazaría.
    const optionValues = within(select)
      .getAllByRole('option')
      .map((option) => (option as HTMLOptionElement).value)
    expect(optionValues).not.toContain('recipe-other')
    expect(optionValues).toEqual(['', 'recipe-own'])
  })

  it('no ofrece el selector de receta al crear una variante nueva (recipe_id solo existe en PATCH)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([], [RECETA_PROPIA])

    renderTab()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nueva variante/ })).toBeInTheDocument())

    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: /Nueva variante/ }))
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    expect(screen.queryByLabelText('Receta override')).not.toBeInTheDocument()
  })

  it('asignar una receta override envía recipe_id en el PATCH y se refleja en la tabla', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([VARIANTE_GRANDE], [RECETA_PROPIA])
    const user = userEvent.setup()

    renderTab()
    await waitFor(() => expect(screen.getAllByText('Grande')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Editar' })[0]!)
    const select = await screen.findByLabelText('Receta override')
    await user.selectOptions(select, 'recipe-own')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('v1 (vigente)')).toHaveLength(2))
  })

  it('sin recipe_id seleccionado, la tabla muestra "Hereda del producto"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([VARIANTE_GRANDE], [RECETA_PROPIA])

    renderTab()

    await waitFor(() => expect(screen.getAllByText('Hereda del producto')).toHaveLength(2))
  })
})
