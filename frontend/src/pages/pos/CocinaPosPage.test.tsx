import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type {
  CategoryResponse,
  ModifierGroupResponse,
  OrderDetailResponse,
  OrderItemResponse,
  OrderResponse,
  Page,
  ProductModifierResponse,
  ProductResponse,
  ProductVariantResponse,
} from '@/api/types'
import { CatalogProvider } from './CatalogContext'
import { CocinaPosPage } from './CocinaPosPage'

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <CatalogProvider>
          <CocinaPosPage />
        </CatalogProvider>
      </ToastProvider>
    </MemoryRouter>,
  )
}

const PRODUCT: ProductResponse = {
  id: 'prod-1',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Hamburguesa',
  sku: 'HAM1',
  precio_venta: '3000.00',
  tiene_receta: false,
  requiere_preparacion: true,
  activo: true,
  disponible: true,
}

function makeItem(overrides: Partial<OrderItemResponse>): OrderItemResponse {
  return {
    id: 'item-x',
    order_id: 'order-1',
    product_id: PRODUCT.id,
    product_variant_id: null,
    cantidad: '1.00',
    precio_unitario: '3000.00',
    estado: 'recibido',
    recipe_id: null,
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    comentario: null,
    modifiers: [],
    enviado_a_cocina_en: '2026-08-17T12:00:00Z',
    en_preparacion_en: null,
    listo_en: null,
    entregado_en: null,
    cancelado_en: null,
    created_at: '2026-08-17T12:00:00Z',
    updated_at: '2026-08-17T12:00:00Z',
    ...overrides,
  }
}

function makeOrder(overrides: Partial<OrderDetailResponse> & { items: OrderItemResponse[] }): OrderDetailResponse {
  return {
    id: 'order-1',
    company_id: 'c1',
    location_id: 'loc-1',
    table_id: 'tbl-1',
    tipo: 'mesa',
    numero_diario: 5,
    estado_servicio: 'en_preparacion',
    usuario_id: 'u1',
    total: '3000.00',
    descuento_total: '0.00',
    propina_total: '0.00',
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    anulada_en: null,
    anulada_por: null,
    created_at: '2026-08-17T12:00:00Z',
    updated_at: '2026-08-17T12:00:00Z',
    payments: [],
    ...overrides,
  }
}

function mockBackend(options: { orders: OrderDetailResponse[] }) {
  const ordersById = new Map(options.orders.map((o) => [o.id, o]))
  const calls: { method: string; pathname: string; body?: unknown }[] = []

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined
    calls.push({ method, pathname: url.pathname, body })

    if (url.pathname === '/api/v1/products' && method === 'GET') {
      return jsonResponse({ items: [PRODUCT], total: 1 } satisfies Page<ProductResponse>)
    }
    if (url.pathname === '/api/v1/categories' && method === 'GET') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<CategoryResponse>)
    }
    if (url.pathname === '/api/v1/modifier-groups' && method === 'GET') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<ModifierGroupResponse>)
    }
    const variantsMatch = /^\/api\/v1\/products\/([^/]+)\/variants$/.exec(url.pathname)
    if (variantsMatch && method === 'GET') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<ProductVariantResponse>)
    }
    const productGroupsMatch = /^\/api\/v1\/products\/([^/]+)\/modifier-groups$/.exec(url.pathname)
    if (productGroupsMatch && method === 'GET') {
      return jsonResponse([] satisfies ProductModifierResponse[])
    }

    if (url.pathname === '/api/v1/orders' && method === 'GET') {
      const estado = url.searchParams.get('estado')
      const locationId = url.searchParams.get('location_id')
      const items: OrderResponse[] = [...ordersById.values()]
        .filter((o) => (!estado || o.estado_servicio === estado) && (!locationId || o.location_id === locationId))
        .map(({ items: _items, ...rest }) => rest)
      return jsonResponse({ items, total: items.length } satisfies Page<OrderResponse>)
    }

    const orderMatch = /^\/api\/v1\/orders\/([^/]+)$/.exec(url.pathname)
    if (orderMatch && method === 'GET') {
      const order = ordersById.get(orderMatch[1]!)
      if (!order) return jsonResponse({ detail: 'Orden no encontrada' }, 404)
      return jsonResponse(order)
    }

    const kitchenStatusMatch = /^\/api\/v1\/orders\/([^/]+)\/items\/([^/]+)\/kitchen-status$/.exec(url.pathname)
    if (kitchenStatusMatch && method === 'PATCH') {
      const [, orderId, itemId] = kitchenStatusMatch
      const order = ordersById.get(orderId!)
      if (!order) return jsonResponse({ detail: 'Orden no encontrada' }, 404)
      const updated = {
        ...order,
        items: order.items.map((item) =>
          item.id === itemId ? { ...item, estado: body?.estado as string } : item,
        ),
      }
      ordersById.set(orderId!, updated)
      const item = updated.items.find((i) => i.id === itemId)!
      return jsonResponse(item)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return { calls }
}

describe('CocinaPosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('agrupa ítems en recibido/en_preparacion por orden, con nombre resuelto, e ignora nuevo/entregado', async () => {
    const order = makeOrder({
      items: [
        makeItem({ id: 'item-recibido', estado: 'recibido' }),
        makeItem({ id: 'item-nuevo', estado: 'nuevo' }),
        makeItem({ id: 'item-entregado', estado: 'entregado' }),
      ],
    })
    mockBackend({ orders: [order] })

    renderPage()

    expect(await screen.findByText('Orden #5')).toBeInTheDocument()
    expect(screen.getByText(/1.00× Hamburguesa/)).toBeInTheDocument()
    // Solo 1 ítem calificado (recibido) -> un único botón de acción.
    expect(screen.getAllByRole('button', { name: /Iniciar preparación|Marcar listo/ })).toHaveLength(1)
  })

  it('transición real "Iniciar preparación" (recibido→en_preparacion) vía PATCH, sin optimismo', async () => {
    const order = makeOrder({ items: [makeItem({ id: 'item-1', estado: 'recibido' })] })
    const { calls } = mockBackend({ orders: [order] })
    const user = userEvent.setup()

    renderPage()

    const button = await screen.findByRole('button', { name: 'Iniciar preparación' })
    await user.click(button)

    await waitFor(() => expect(screen.getByRole('button', { name: 'Marcar listo' })).toBeInTheDocument())
    const patchCall = calls.find(
      (c) => c.pathname === '/api/v1/orders/order-1/items/item-1/kitchen-status' && c.method === 'PATCH',
    )
    expect(patchCall?.body).toEqual({ estado: 'en_preparacion' })
  })

  it('"Marcar listo" saca el ítem de la Vista de Cocina (ya no es recibido/en_preparacion)', async () => {
    const order = makeOrder({ items: [makeItem({ id: 'item-1', estado: 'en_preparacion' })] })
    const { calls } = mockBackend({ orders: [order] })
    const user = userEvent.setup()

    renderPage()

    const button = await screen.findByRole('button', { name: 'Marcar listo' })
    await user.click(button)

    await waitFor(() => expect(screen.getByText('No hay ítems pendientes de preparación')).toBeInTheDocument())
    const patchCall = calls.find(
      (c) => c.pathname === '/api/v1/orders/order-1/items/item-1/kitchen-status' && c.method === 'PATCH',
    )
    expect(patchCall?.body).toEqual({ estado: 'listo' })
  })

  it('sin ítems pendientes: muestra estado vacío', async () => {
    mockBackend({ orders: [] })

    renderPage()

    expect(await screen.findByText('No hay ítems pendientes de preparación')).toBeInTheDocument()
  })
})
