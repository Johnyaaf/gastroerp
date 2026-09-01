import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { Page, PurchaseOrderResponse, PurchaseResponse, SupplierResponse } from '@/api/types'
import { RecepcionesPage } from './RecepcionesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/recepciones']}>
      <Routes>
        <Route path="/recepciones" element={<RecepcionesPage />} />
        <Route path="/recepciones/nueva" element={<p>Nueva recepción</p>} />
        <Route path="/recepciones/:purchaseId" element={<p>Detalle de recepción</p>} />
        <Route path="/ordenes-compra/:orderId" element={<p>Detalle de orden</p>} />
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

const ORDER_A: PurchaseOrderResponse = {
  id: 'po-1',
  company_id: 'c1',
  location_id: 'loc-1',
  supplier_id: 'sup-1',
  usuario_id: 'u-1',
  estado: 'recibida_completa',
  fecha: '2026-08-20',
  created_at: '2026-08-20T10:00:00Z',
  updated_at: '2026-08-20T10:00:00Z',
}

function makePurchase(id: string, overrides: Partial<PurchaseResponse> = {}): PurchaseResponse {
  return {
    id,
    purchase_order_id: null,
    company_id: 'c1',
    location_id: 'loc-1',
    supplier_id: 'sup-1',
    usuario_id: 'u-1',
    fecha: '2026-08-31',
    numero_documento: 'FAC-001',
    created_at: '2026-08-31T10:00:00Z',
    updated_at: '2026-08-31T10:00:00Z',
    ...overrides,
  }
}

function mockBackend(purchases: PurchaseResponse[], orders: PurchaseOrderResponse[] = []) {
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
    if (url.pathname === '/api/v1/purchases') {
      const body: Page<PurchaseResponse> = { items: purchases, total: purchases.length }
      return jsonResponse(body)
    }

    throw new Error(`Ruta no mockeada: ${url.pathname}`)
  })
}

describe('RecepcionesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ locations: [{ id: 'loc-1', nombre: 'Local Centro' }] })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('resuelve proveedor y local, muestra fecha y número de documento', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([makePurchase('purchase-1')])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.getAllByText('Local Centro').length).toBeGreaterThan(0)
    expect(screen.getAllByText('31-08-2026').length).toBeGreaterThan(0)
    expect(screen.getAllByText('FAC-001').length).toBeGreaterThan(0)
  })

  it('sin purchase_order_id: muestra "Sin orden"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([makePurchase('purchase-1', { purchase_order_id: null })])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Sin orden').length).toBeGreaterThan(0))
  })

  it('con purchase_order_id: resuelve la orden vinculada y enlaza a su detalle', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([makePurchase('purchase-1', { purchase_order_id: 'po-1' })], [ORDER_A])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Orden del 20-08-2026').length).toBeGreaterThan(0))
    expect(screen.getAllByRole('link', { name: 'Orden del 20-08-2026' })[0]).toHaveAttribute(
      'href',
      '/ordenes-compra/po-1',
    )
  })

  it('sin purchases.manage no ve el botón "Nueva recepción"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'purchases.view' })
    mockBackend([makePurchase('purchase-1')])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.queryByRole('link', { name: /Nueva recepción/ })).not.toBeInTheDocument()
  })

  it('con purchases.manage ve el botón "Nueva recepción"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderPage()

    await waitFor(() => expect(screen.getByRole('link', { name: /Nueva recepción/ })).toBeInTheDocument())
  })

  it('sin recepciones: estado vacío con acción de crear la primera', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])

    renderPage()

    await waitFor(() => expect(screen.getByText('Todavía no hay recepciones registradas')).toBeInTheDocument())
    expect(screen.getByRole('link', { name: /Crear la primera/ })).toBeInTheDocument()
  })

  it.each(['CAJERO', 'GARZON', 'COCINA'])(
    '%s (sin ningún permiso de Compras, preset ya cerrado del backend §G): no ve "Nueva recepción"',
    async (roleCode) => {
      // Los 3 roles comparten el mismo preset: ninguno de los 7 códigos de
      // Compras, ni siquiera `.view` (§G). El acceso a la ruta en sí ya lo
      // resuelve `PermissionRoute`/`purchases.view` a nivel de router — acá
      // se verifica el efecto puntual en esta pantalla: sin `.manage`, la
      // acción de alta queda oculta, no solo deshabilitada.
      mockUseAuth.mockReturnValue({ hasPermission: () => false, me: { role_code: roleCode } })
      mockBackend([])

      renderPage()

      await waitFor(() => expect(screen.getByText('Todavía no hay recepciones registradas')).toBeInTheDocument())
      expect(screen.queryByRole('link', { name: /Nueva recepción/ })).not.toBeInTheDocument()
      expect(screen.queryByRole('link', { name: /Crear la primera/ })).not.toBeInTheDocument()
    },
  )
})
