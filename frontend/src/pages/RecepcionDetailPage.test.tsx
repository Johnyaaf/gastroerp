import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { IngredientResponse, Page, PurchaseDetailResponse, SupplierResponse } from '@/api/types'
import { RecepcionDetailPage } from './RecepcionDetailPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route path="/recepciones/:purchaseId" element={<RecepcionDetailPage />} />
          <Route path="/ordenes-compra/:orderId" element={<p>Detalle de orden</p>} />
        </Routes>
      </ToastProvider>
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
const INGREDIENTE_HARINA: IngredientResponse = {
  id: 'ing-1',
  company_id: 'c1',
  nombre: 'Harina',
  unit_of_measure_id: 'uom-1',
  activo: true,
}

function makePurchaseDetail(overrides: Partial<PurchaseDetailResponse> = {}): PurchaseDetailResponse {
  return {
    id: 'purchase-1',
    purchase_order_id: null,
    company_id: 'c1',
    location_id: 'loc-1',
    supplier_id: 'sup-1',
    usuario_id: 'u-1',
    fecha: '2026-08-31',
    numero_documento: 'FAC-001',
    created_at: '2026-08-31T10:00:00Z',
    updated_at: '2026-08-31T10:00:00Z',
    items: [
      {
        id: 'ri-1',
        purchase_id: 'purchase-1',
        ingredient_id: 'ing-1',
        cantidad_recibida: '20',
        costo_unitario_real: '500',
        cantidad_devuelta: '0',
      },
    ],
    ...overrides,
  }
}

function mockBackend(options: {
  purchase?: PurchaseDetailResponse
  onReturn?: (body: Record<string, unknown>) => Response
} = {}) {
  const purchase = options.purchase ?? makePurchaseDetail()
  const returnCalls: Record<string, unknown>[] = []

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/suppliers' && method === 'GET') {
      const body: Page<SupplierResponse> = { items: [PROVEEDOR_A], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/ingredients' && method === 'GET') {
      const body: Page<IngredientResponse> = { items: [INGREDIENTE_HARINA], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === `/api/v1/purchases/${purchase.id}` && method === 'GET') {
      return jsonResponse(purchase)
    }
    const returnMatch = url.pathname.match(
      new RegExp(`^/api/v1/purchases/${purchase.id}/receipt-items/([^/]+)/return$`),
    )
    if (returnMatch && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      returnCalls.push(body)
      if (options.onReturn) return options.onReturn(body)
      const item = purchase.items.find((i) => i.id === returnMatch[1])!
      item.cantidad_devuelta = String(Number(item.cantidad_devuelta) + Number(body.cantidad_devuelta))
      return jsonResponse(item)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return { purchase, returnCalls }
}

describe('RecepcionDetailPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ locations: [{ id: 'loc-1', nombre: 'Local Centro' }] })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('muestra proveedor, local, fecha, número de documento y "Sin orden"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()

    renderAt('/recepciones/purchase-1')

    // El encabezado combina proveedor/local/fecha en un solo string
    // compacto -- se verifica con un matcher parcial, no texto exacto.
    await waitFor(() =>
      expect(screen.getByText(/Distribuidora Central · Local Centro · 31-08-2026/)).toBeInTheDocument(),
    )
    expect(screen.getByText('FAC-001')).toBeInTheDocument()
    expect(screen.getByText('Sin orden')).toBeInTheDocument()
    expect(screen.getAllByText('Harina').length).toBeGreaterThan(0)
  })

  it('con orden vinculada: enlaza a su detalle en vez de "Sin orden"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ purchase: makePurchaseDetail({ purchase_order_id: 'po-1' }) })

    renderAt('/recepciones/purchase-1')

    await waitFor(() => expect(screen.getByRole('link', { name: 'Ver orden' })).toBeInTheDocument())
    expect(screen.getByRole('link', { name: 'Ver orden' })).toHaveAttribute('href', '/ordenes-compra/po-1')
  })

  it('sin purchases.return: el botón "Devolver" está AUSENTE, no solo deshabilitado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'purchases.view' })
    mockBackend()

    renderAt('/recepciones/purchase-1')

    await waitFor(() => expect(screen.getAllByText('Harina').length).toBeGreaterThan(0))
    expect(screen.queryByRole('button', { name: 'Devolver' })).not.toBeInTheDocument()
  })

  it.each(['CAJERO', 'GARZON', 'COCINA'])(
    '%s (sin ningún permiso de Compras, preset ya cerrado del backend §G): sin "Devolver"',
    async (roleCode) => {
      mockUseAuth.mockReturnValue({ hasPermission: () => false, me: { role_code: roleCode } })
      mockBackend()

      renderAt('/recepciones/purchase-1')

      await waitFor(() => expect(screen.getAllByText('Harina').length).toBeGreaterThan(0))
      expect(screen.queryByRole('button', { name: 'Devolver' })).not.toBeInTheDocument()
    },
  )

  it('con purchases.return y saldo disponible: el botón "Devolver" aparece', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()

    renderAt('/recepciones/purchase-1')

    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Devolver' }).length).toBeGreaterThan(0))
  })

  it('línea ya devuelta por completo (saldo neto = 0): sin botón "Devolver" para esa línea', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({
      purchase: makePurchaseDetail({
        items: [
          {
            id: 'ri-1', purchase_id: 'purchase-1', ingredient_id: 'ing-1',
            cantidad_recibida: '20', costo_unitario_real: '500', cantidad_devuelta: '20',
          },
        ],
      }),
    })

    renderAt('/recepciones/purchase-1')

    await waitFor(() => expect(screen.getAllByText('Harina').length).toBeGreaterThan(0))
    expect(screen.queryByRole('button', { name: 'Devolver' })).not.toBeInTheDocument()
  })

  it('devolución exitosa: registra la devolución y refresca cantidad_devuelta', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/recepciones/purchase-1')
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Devolver' }).length).toBeGreaterThan(0))

    await user.click(screen.getAllByRole('button', { name: 'Devolver' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Devolver a proveedor' })
    expect(within(dialog).getByText(/disponible neto: 20/)).toBeInTheDocument()

    await user.type(within(dialog).getByLabelText('Cantidad a devolver'), '5')
    await user.type(within(dialog).getByLabelText('Motivo'), 'Llegó dañado')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar devolución' }))

    await waitFor(() => expect(backend.returnCalls).toHaveLength(1))
    expect(backend.returnCalls[0]).toMatchObject({ cantidad_devuelta: '5', motivo: 'Llegó dañado' })
    expect(await screen.findByText('Devolución registrada correctamente.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('5')).toHaveLength(2))
  })

  it('devolución que excede el saldo neto: 422 real, muestra el mensaje del backend con el saldo disponible', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend({
      onReturn: () =>
        new Response(
          JSON.stringify({ detail: 'No se puede devolver más de la cantidad disponible neta (20)' }),
          { status: 422, headers: { 'Content-Type': 'application/json' } },
        ),
    })
    const user = userEvent.setup()

    renderAt('/recepciones/purchase-1')
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Devolver' }).length).toBeGreaterThan(0))

    await user.click(screen.getAllByRole('button', { name: 'Devolver' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Devolver a proveedor' })

    await user.type(within(dialog).getByLabelText('Cantidad a devolver'), '25')
    await user.type(within(dialog).getByLabelText('Motivo'), 'No es lo pedido')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar devolución' }))

    expect(
      await screen.findByText('No se puede devolver más de la cantidad disponible neta (20)'),
    ).toBeInTheDocument()
    expect(backend.returnCalls).toHaveLength(1)
    // El modal sigue abierto -- no se descarta la devolución fallida en silencio.
    expect(screen.getByRole('dialog', { name: 'Devolver a proveedor' })).toBeInTheDocument()
  })

  it('devolución sin motivo: rechazo client-side, sin llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/recepciones/purchase-1')
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Devolver' }).length).toBeGreaterThan(0))

    await user.click(screen.getAllByRole('button', { name: 'Devolver' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Devolver a proveedor' })
    await user.type(within(dialog).getByLabelText('Cantidad a devolver'), '5')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar devolución' }))

    expect(await screen.findByText('El motivo es obligatorio')).toBeInTheDocument()
    expect(backend.returnCalls).toHaveLength(0)
  })
})
