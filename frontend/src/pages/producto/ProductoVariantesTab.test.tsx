import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { KitchenStationResponse, Page, ProductVariantResponse } from '@/api/types'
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
  activo: true,
}

function mockBackend(initial: ProductVariantResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/kitchen-stations') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<KitchenStationResponse>)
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
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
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
})
