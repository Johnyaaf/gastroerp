import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { Page, PurchaseOrderResponse, SupplierResponse } from '@/api/types'
import { OrdenesCompraPage } from './OrdenesCompraPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/ordenes-compra']}>
      <Routes>
        <Route path="/ordenes-compra" element={<OrdenesCompraPage />} />
        <Route path="/ordenes-compra/nueva" element={<p>Nueva orden</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const PROVEEDOR_A: SupplierResponse = {
  id: 'sup-1',
  company_id: 'c1',
  nombre: 'Distribuidora Central',
  rut: '12345678-5',
  condiciones_pago: null,
  activo: true,
}

function makeOrder(id: string, estado: string): PurchaseOrderResponse {
  return {
    id,
    company_id: 'c1',
    location_id: 'loc-1',
    supplier_id: 'sup-1',
    usuario_id: 'u-1',
    estado,
    fecha: '2026-08-31',
    created_at: '2026-08-31T10:00:00Z',
    updated_at: '2026-08-31T10:00:00Z',
  }
}

function mockBackend(orders: PurchaseOrderResponse[]) {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
    const url = new URL(String(input))

    if (url.pathname === '/api/v1/suppliers') {
      const body: Page<SupplierResponse> = { items: [PROVEEDOR_A], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/purchase-orders') {
      const body: Page<PurchaseOrderResponse> = { items: orders, total: orders.length }
      return jsonResponse(body)
    }

    throw new Error(`Ruta no mockeada: ${url.pathname}`)
  })
}

describe('OrdenesCompraPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ locations: [{ id: 'loc-1', nombre: 'Local Centro' }] })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('resuelve proveedor y local, muestra el badge de estado y la fecha', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([makeOrder('po-1', 'borrador')])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.getAllByText('Local Centro').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Borrador').length).toBeGreaterThan(0)
    expect(screen.getAllByText('31-08-2026').length).toBeGreaterThan(0)
  })

  it.each([
    ['borrador', 'Borrador'],
    ['enviada', 'Enviada'],
    ['recibida_parcial', 'Recibida parcial'],
    ['recibida_completa', 'Recibida completa'],
    ['cancelada', 'Cancelada'],
  ])('muestra el badge correcto para estado=%s', async (estado, label) => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([makeOrder('po-1', estado)])

    renderPage()

    await waitFor(() => expect(screen.getAllByText(label).length).toBeGreaterThan(0))
  })

  it('sin purchase_orders.manage no ve el botón "Nueva orden"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'purchase_orders.view' })
    mockBackend([makeOrder('po-1', 'borrador')])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.queryByRole('link', { name: /Nueva orden/ })).not.toBeInTheDocument()
  })

  it('con purchase_orders.manage ve el botón "Nueva orden"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderPage()

    await waitFor(() => expect(screen.getByRole('link', { name: /Nueva orden/ })).toBeInTheDocument())
  })

  it('sin órdenes: estado vacío con acción de crear la primera', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderPage()

    await waitFor(() => expect(screen.getByText('Todavía no hay órdenes de compra')).toBeInTheDocument())
    expect(screen.getByRole('link', { name: /Crear la primera/ })).toBeInTheDocument()
  })
})
