import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CategoryResponse, KitchenStationResponse, Page, ProductResponse } from '@/api/types'
import { ProductoFormPage } from './ProductoFormPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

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
  kitchen_station_id: null,
  nombre: 'Coca-Cola',
  sku: 'BEB-001',
  precio_venta: '1500',
  tiene_receta: false,
  requiere_preparacion: false,
  activo: true,
  disponible: true,
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route path="/productos" element={<p>Lista de productos</p>} />
          <Route path="/productos/nuevo" element={<ProductoFormPage />} />
          <Route path="/productos/:productId" element={<ProductoFormPage />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

function baseHandlers(state: { products: ProductResponse[] }) {
  return async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/categories') {
      return jsonResponse({ items: [CATEGORIA_BEBIDAS], total: 1 } satisfies Page<CategoryResponse>)
    }
    if (url.pathname === '/api/v1/kitchen-stations') {
      return jsonResponse({ items: [ESTACION_BARRA], total: 1 } satisfies Page<KitchenStationResponse>)
    }
    if (url.pathname === '/api/v1/products' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<ProductResponse>
      const created: ProductResponse = {
        id: 'p-new',
        company_id: 'c1',
        category_id: payload.category_id ?? 'cat-1',
        kitchen_station_id: payload.kitchen_station_id ?? null,
        nombre: payload.nombre ?? '',
        sku: payload.sku ?? '',
        precio_venta: payload.precio_venta ?? '0',
        tiene_receta: false,
        requiere_preparacion: payload.requiere_preparacion ?? false,
        activo: true,
        disponible: true,
      }
      state.products.push(created)
      return jsonResponse(created, 201)
    }
    const getMatch = url.pathname.match(/^\/api\/v1\/products\/([^/]+)$/)
    if (getMatch && method === 'GET') {
      const found = state.products.find((p) => p.id === getMatch[1])
      if (!found) return jsonResponse({ detail: 'No encontrado' }, 404)
      return jsonResponse(found)
    }
    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  }
}

describe('ProductoFormPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('crear: las tabs Variantes/Modificadores/Receta están deshabilitadas hasta guardar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(baseHandlers({ products: [] }))

    renderAt('/productos/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    expect(screen.getByRole('button', { name: 'Variantes' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Modificadores' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Receta' })).toBeDisabled()
  })

  it('crear: producto simple sin categoría/precio válidos es rechazado antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(baseHandlers({ products: [] }))
    const user = userEvent.setup()

    renderAt('/productos/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    await user.type(screen.getByLabelText('Nombre'), 'Producto sin categoría')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('El SKU es obligatorio')).toBeInTheDocument()
    expect(screen.getByText('Debe seleccionar una categoría')).toBeInTheDocument()
    expect(screen.getByText('El precio debe ser mayor a 0')).toBeInTheDocument()
  })

  it('crear un producto simple sin preparación: no exige estación de cocina', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const state = { products: [] as ProductResponse[] }
    vi.spyOn(globalThis, 'fetch').mockImplementation(baseHandlers(state))
    const user = userEvent.setup()

    renderAt('/productos/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    await user.type(screen.getByLabelText('Nombre'), 'Sprite')
    await user.type(screen.getByLabelText('SKU'), 'BEB-002')
    await user.selectOptions(screen.getByLabelText('Categoría'), 'cat-1')
    await user.type(screen.getByLabelText('Precio de venta'), '1500')
    await user.click(screen.getByLabelText('No requiere preparación (ej. bebida embotellada)'))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(state.products.some((p) => p.nombre === 'Sprite')).toBe(true))
  })

  it('editar: precarga los datos y permite alternar estado/disponibilidad', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      baseHandlers({ products: [PRODUCTO_COCA] }) as unknown as typeof fetch,
    )

    renderAt('/productos/p-1')

    await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Coca-Cola'))
    expect(screen.getByLabelText('SKU')).toHaveValue('BEB-001')
    expect(screen.getByRole('button', { name: 'Variantes' })).not.toBeDisabled()
    expect(screen.getByRole('button', { name: 'Marcar no disponible' })).toBeInTheDocument()
  })

  it('editar: la tab "Receta" ya no queda deshabilitada a propósito (11_FRONTEND_MODULE_04_SPEC.md §E.3, Bloque 2)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      baseHandlers({ products: [PRODUCTO_COCA] }) as unknown as typeof fetch,
    )

    renderAt('/productos/p-1')

    await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Coca-Cola'))
    const recetaTab = screen.getByRole('button', { name: 'Receta' })
    expect(recetaTab).not.toBeDisabled()
    expect(recetaTab).not.toHaveAttribute('title', 'Disponible cuando se implemente el Módulo de Recetas')
  })

  it('sin products.manage: el formulario queda deshabilitado y sin botón Guardar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.view' })
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      baseHandlers({ products: [PRODUCTO_COCA] }) as unknown as typeof fetch,
    )

    renderAt('/productos/p-1')

    await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Coca-Cola'))
    expect(screen.getByLabelText('Nombre')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Guardar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Marcar no disponible' })).not.toBeInTheDocument()
  })
})
