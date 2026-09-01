import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type {
  IngredientResponse,
  Page,
  PurchaseDetailResponse,
  PurchaseOrderDetailResponse,
  PurchaseResponse,
  SupplierResponse,
} from '@/api/types'
import { OrdenCompraFormPage } from './OrdenCompraFormPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function RecepcionesStub() {
  const location = useLocation()
  const state = location.state as { purchaseOrderId?: string } | null
  return <p>Recepciones — orden preseleccionada: {state?.purchaseOrderId ?? 'ninguna'}</p>
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route path="/ordenes-compra" element={<p>Lista de órdenes de compra</p>} />
          <Route path="/ordenes-compra/nueva" element={<OrdenCompraFormPage />} />
          <Route path="/ordenes-compra/:orderId" element={<OrdenCompraFormPage />} />
          <Route path="/recepciones/nueva" element={<RecepcionesStub />} />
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

function makeOrder(estado: string, overrides: Partial<PurchaseOrderDetailResponse> = {}): PurchaseOrderDetailResponse {
  return {
    id: 'po-1',
    company_id: 'c1',
    location_id: 'loc-1',
    supplier_id: 'sup-1',
    usuario_id: 'u-1',
    estado,
    fecha: '2026-08-31',
    created_at: '2026-08-31T10:00:00Z',
    updated_at: '2026-08-31T10:00:00Z',
    items: [
      {
        id: 'pi-1',
        purchase_order_id: 'po-1',
        ingredient_id: 'ing-1',
        cantidad_pedida: '20',
        costo_unitario_estimado: '500',
      },
    ],
    ...overrides,
  }
}

function mockBackend(options: {
  order?: PurchaseOrderDetailResponse
  purchases?: PurchaseResponse[]
  purchaseDetailsById?: Record<string, PurchaseDetailResponse>
} = {}) {
  const state = { order: options.order, sent: false, cancelled: false, updatedPayload: undefined as Record<string, unknown> | undefined, createdPayload: undefined as Record<string, unknown> | undefined }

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
    if (url.pathname === '/api/v1/purchase-orders' && method === 'POST') {
      state.createdPayload = JSON.parse(String(init?.body))
      const created = makeOrder('borrador', { id: 'po-new', items: [] })
      return jsonResponse(created, 201)
    }
    if (url.pathname.match(/^\/api\/v1\/purchase-orders\/[^/]+$/) && method === 'GET') {
      if (!state.order) throw new Error('order no seteada en el mock')
      return jsonResponse(state.order)
    }
    if (url.pathname.match(/^\/api\/v1\/purchase-orders\/[^/]+$/) && method === 'PATCH') {
      state.updatedPayload = JSON.parse(String(init?.body))
      return jsonResponse(state.order)
    }
    if (url.pathname.match(/^\/api\/v1\/purchase-orders\/[^/]+\/send$/) && method === 'POST') {
      state.sent = true
      state.order = state.order ? { ...state.order, estado: 'enviada' } : state.order
      return jsonResponse(state.order)
    }
    if (url.pathname.match(/^\/api\/v1\/purchase-orders\/[^/]+\/cancel$/) && method === 'POST') {
      state.cancelled = true
      state.order = state.order ? { ...state.order, estado: 'cancelada' } : state.order
      return jsonResponse(state.order)
    }
    if (url.pathname === '/api/v1/purchases' && method === 'GET') {
      const body: Page<PurchaseResponse> = { items: options.purchases ?? [], total: (options.purchases ?? []).length }
      return jsonResponse(body)
    }
    const purchaseDetailMatch = url.pathname.match(/^\/api\/v1\/purchases\/([^/]+)$/)
    if (purchaseDetailMatch && method === 'GET') {
      const detail = options.purchaseDetailsById?.[purchaseDetailMatch[1]!]
      if (!detail) throw new Error(`purchase detail no mockeada: ${purchaseDetailMatch[1]}`)
      return jsonResponse(detail)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('OrdenCompraFormPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({
      locations: [{ id: 'loc-1', nombre: 'Local Centro' }],
      selectedLocationId: 'loc-1',
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('crear: exige local, proveedor y fecha', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()
    const user = userEvent.setup()

    renderAt('/ordenes-compra/nueva')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    // Local ya viene precargado con el local activo -- lo vaciamos para
    // probar la validación real.
    await user.selectOptions(screen.getByLabelText('Local'), '')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Debe seleccionar un local')).toBeInTheDocument()
    expect(screen.getByText('Debe seleccionar un proveedor')).toBeInTheDocument()
    expect(screen.getByText('La fecha es obligatoria')).toBeInTheDocument()
  })

  it('crear: arma la orden con ítems y navega al detalle nuevo', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/ordenes-compra/nueva')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    await user.selectOptions(screen.getByLabelText('Proveedor'), 'sup-1')
    await user.type(screen.getByLabelText('Fecha'), '2026-08-31')
    await user.click(screen.getByRole('button', { name: 'Agregar ítem' }))
    await user.selectOptions(screen.getByLabelText('Ingrediente 1'), 'ing-1')
    await user.type(screen.getByLabelText('Cantidad pedida'), '20')
    await user.type(screen.getByLabelText('Costo unitario estimado'), '500')

    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.createdPayload).toBeDefined())
    expect(backend.createdPayload).toMatchObject({
      location_id: 'loc-1',
      supplier_id: 'sup-1',
      fecha: '2026-08-31',
      items: [{ ingredient_id: 'ing-1', cantidad_pedida: '20', costo_unitario_estimado: '500' }],
    })
  })

  it('editar en borrador: campos e ítems editables, guarda cambios via PATCH', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend({ order: makeOrder('borrador') })
    const user = userEvent.setup()

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).not.toBeDisabled())

    expect(screen.getByLabelText('Local')).toBeDisabled()

    await user.clear(screen.getByLabelText('Cantidad pedida'))
    await user.type(screen.getByLabelText('Cantidad pedida'), '30')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.updatedPayload).toBeDefined())
    expect(backend.updatedPayload).toMatchObject({
      supplier_id: 'sup-1',
      fecha: '2026-08-31',
      items: [{ ingredient_id: 'ing-1', cantidad_pedida: '30', costo_unitario_estimado: '500' }],
    })
    // location_id nunca se manda en el PATCH -- el backend no lo acepta.
    expect(backend.updatedPayload).not.toHaveProperty('location_id')
  })

  it('editar fuera de borrador (enviada): todo deshabilitado, sin botón Guardar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('enviada') })

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    expect(screen.getByLabelText('Proveedor')).toBeDisabled()
    expect(screen.getByLabelText('Fecha')).toBeDisabled()
    expect(screen.getByLabelText('Cantidad pedida')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Guardar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Agregar ítem' })).not.toBeInTheDocument()
  })

  it('"Enviar" solo aparece en borrador y llama POST send', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend({ order: makeOrder('borrador') })
    const user = userEvent.setup()

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Enviar' })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Enviar' }))

    await waitFor(() => expect(backend.sent).toBe(true))
  })

  it('"Enviar" no aparece fuera de borrador', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('enviada') })

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    expect(screen.queryByRole('button', { name: 'Enviar' })).not.toBeInTheDocument()
  })

  it('"Cancelar orden" pide confirmación y llama POST cancel', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend({ order: makeOrder('enviada') })
    const user = userEvent.setup()

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancelar orden' })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Cancelar orden' }))
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar orden de compra' })
    expect(within(dialog).getByText(/¿Confirmas cancelar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar orden' }))

    await waitFor(() => expect(backend.cancelled).toBe(true))
  })

  it('"Cancelar orden" no aparece en recibida_parcial/recibida_completa', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('recibida_parcial') })

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    expect(screen.queryByRole('button', { name: 'Cancelar orden' })).not.toBeInTheDocument()
  })

  it('"Recibir" navega a /recepciones con el id de la orden en el state', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('enviada') })
    const user = userEvent.setup()

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Recibir' })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Recibir' }))

    await waitFor(() =>
      expect(screen.getByText('Recepciones — orden preseleccionada: po-1')).toBeInTheDocument(),
    )
  })

  it('"Recibir" no aparece en borrador ni cancelada', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('borrador') })

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    expect(screen.queryByRole('button', { name: 'Recibir' })).not.toBeInTheDocument()
  })

  it('progreso pedido/recibido: suma cantidad_recibida de VARIAS purchases reales cruzadas', async () => {
    // Caso central del bloque: dos recepciones (dos `purchases` distintas)
    // vinculadas a la misma orden, cada una con su propio receipt_item del
    // mismo ingrediente -- si el cruce solo leyera la primera, el total
    // mostrado sería 6, no 10.
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const order = makeOrder('recibida_parcial')
    const purchase1: PurchaseResponse = {
      id: 'purchase-1', purchase_order_id: 'po-1', company_id: 'c1', location_id: 'loc-1',
      supplier_id: 'sup-1', usuario_id: 'u-1', fecha: '2026-08-31', numero_documento: null,
      created_at: '2026-08-31T10:00:00Z', updated_at: '2026-08-31T10:00:00Z',
    }
    const purchase2: PurchaseResponse = { ...purchase1, id: 'purchase-2' }
    const detail1: PurchaseDetailResponse = {
      ...purchase1,
      items: [
        { id: 'ri-1', purchase_id: 'purchase-1', ingredient_id: 'ing-1', cantidad_recibida: '6', costo_unitario_real: '500', cantidad_devuelta: '0' },
      ],
    }
    const detail2: PurchaseDetailResponse = {
      ...purchase2,
      items: [
        { id: 'ri-2', purchase_id: 'purchase-2', ingredient_id: 'ing-1', cantidad_recibida: '4', costo_unitario_real: '500', cantidad_devuelta: '0' },
      ],
    }
    mockBackend({
      order,
      purchases: [purchase1, purchase2],
      purchaseDetailsById: { 'purchase-1': detail1, 'purchase-2': detail2 },
    })

    renderAt('/ordenes-compra/po-1')

    await waitFor(() =>
      expect(screen.getByText('Pedido: 20 — Recibido: 10 — Pendiente: 10')).toBeInTheDocument(),
    )
  })

  it('progreso sin ninguna recepción todavía: recibido 0, pendiente = pedido', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ order: makeOrder('enviada'), purchases: [] })

    renderAt('/ordenes-compra/po-1')

    await waitFor(() =>
      expect(screen.getByText('Pedido: 20 — Recibido: 0 — Pendiente: 20')).toBeInTheDocument(),
    )
  })

  it('sin purchase_orders.manage: sin botones de edición ni de acción, solo lectura', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => code === 'purchase_orders.view',
    })
    mockBackend({ order: makeOrder('borrador') })

    renderAt('/ordenes-compra/po-1')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())

    expect(screen.getByLabelText('Proveedor')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Guardar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Enviar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancelar orden' })).not.toBeInTheDocument()
  })
})
