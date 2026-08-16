import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CategoryResponse, KitchenStationResponse, Page, ProductResponse } from '@/api/types'
import { ProductosPage } from './ProductosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <ProductosPage />
      </ToastProvider>
    </MemoryRouter>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const CATEGORIA_BEBIDAS: CategoryResponse = {
  id: 'cat-1',
  company_id: 'c1',
  parent_id: null,
  nombre: 'Bebidas',
  orden: 0,
  activo: true,
}
const ESTACION_BARRA: KitchenStationResponse = { id: 'ks-1', location_id: 'loc-1', nombre: 'Barra', activo: true }

const PRODUCTO_COCA: ProductResponse = {
  id: 'p-1',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: 'ks-1',
  nombre: 'Coca-Cola',
  sku: 'BEB-001',
  precio_venta: '1500',
  tiene_receta: false,
  requiere_preparacion: true,
  activo: true,
  disponible: true,
}
const PRODUCTO_SPRITE: ProductResponse = {
  id: 'p-2',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Sprite',
  sku: 'BEB-002',
  precio_venta: '1500',
  tiene_receta: false,
  requiere_preparacion: false,
  activo: true,
  disponible: false,
}

function mockBackend(products: ProductResponse[]) {
  const state = { products: [...products] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/categories') {
      return jsonResponse({ items: [CATEGORIA_BEBIDAS], total: 1 } satisfies Page<CategoryResponse>)
    }
    if (url.pathname === '/api/v1/kitchen-stations') {
      return jsonResponse({ items: [ESTACION_BARRA], total: 1 } satisfies Page<KitchenStationResponse>)
    }
    if (url.pathname === '/api/v1/products' && method === 'GET') {
      const body: Page<ProductResponse> = { items: state.products, total: state.products.length }
      return jsonResponse(body)
    }
    const toggleMatch = url.pathname.match(/^\/api\/v1\/products\/([^/]+)\/toggle-availability$/)
    if (toggleMatch && method === 'POST') {
      const id = toggleMatch[1]
      state.products = state.products.map((p) => (p.id === id ? { ...p, disponible: !p.disponible } : p))
      return jsonResponse(state.products.find((p) => p.id === id))
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/products\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.products = state.products.map((p) => (p.id === id ? { ...p, activo: false } : p))
      return jsonResponse(state.products.find((p) => p.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ProductosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista productos con categoría, estación y precio', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PRODUCTO_COCA, PRODUCTO_SPRITE])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Coca-Cola')).toHaveLength(2))
    // "Bebidas"/"Barra" también aparecen como <option> en los filtros — se
    // excluyen para contar solo las celdas de la tabla (desktop + móvil).
    const notOption = (elements: HTMLElement[]) => elements.filter((el) => el.tagName !== 'OPTION')
    expect(notOption(screen.getAllByText('Bebidas'))).toHaveLength(4)
    expect(notOption(screen.getAllByText('Barra'))).toHaveLength(2)
    expect(screen.getAllByText('$1500')).toHaveLength(4)
  })

  it('el filtro de disponibilidad es client-side sobre lo ya cargado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PRODUCTO_COCA, PRODUCTO_SPRITE])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Coca-Cola')).toHaveLength(2))

    await user.selectOptions(screen.getByLabelText('Disponibilidad'), 'false')

    await waitFor(() => expect(screen.queryByText('Coca-Cola')).not.toBeInTheDocument())
    expect(screen.getAllByText('Sprite')).toHaveLength(2)
  })

  it('la búsqueda por nombre/SKU tiene debounce y filtra en el cliente', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PRODUCTO_COCA, PRODUCTO_SPRITE])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Coca-Cola')).toHaveLength(2))

    await user.type(screen.getByLabelText('Buscar'), 'BEB-002')

    await waitFor(() => expect(screen.queryByText('Coca-Cola')).not.toBeInTheDocument(), { timeout: 2000 })
    expect(screen.getAllByText('Sprite')).toHaveLength(2)
  })

  it('el toggle de disponibilidad es inline y optimista, revierte si el backend falla', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input))
      const method = init?.method ?? 'GET'
      if (url.pathname === '/api/v1/categories') return jsonResponse({ items: [CATEGORIA_BEBIDAS], total: 1 })
      if (url.pathname === '/api/v1/kitchen-stations') return jsonResponse({ items: [ESTACION_BARRA], total: 1 })
      if (url.pathname === '/api/v1/products' && method === 'GET') {
        return jsonResponse({ items: [PRODUCTO_COCA], total: 1 })
      }
      if (url.pathname === '/api/v1/products/p-1/toggle-availability') {
        // Delay artificial: sin esto, la reversión podría ocurrir antes de
        // que el primer poll de waitFor alcance a observar el estado
        // optimista intermedio.
        await new Promise((resolve) => setTimeout(resolve, 50))
        return jsonResponse({ detail: 'Error inesperado' }, 500)
      }
      throw new Error('no mockeado')
    })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Disponible', { selector: 'span' })).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Alternar disponibilidad de Coca-Cola' })[0]!)

    // Cambia visualmente de inmediato (optimista)...
    await waitFor(() => expect(screen.getAllByText('No disponible', { selector: 'span' })).toHaveLength(2))
    // ...y revierte cuando el backend falla.
    await waitFor(() => expect(screen.getAllByText('Disponible', { selector: 'span' })).toHaveLength(2))
  })

  it('sin products.manage no puede alternar disponibilidad ni ve acciones de escritura', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.view' })
    mockBackend([PRODUCTO_COCA])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Coca-Cola')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Alternar disponibilidad/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Nuevo producto/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Editar' })).not.toBeInTheDocument()
  })
})
