import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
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
import { RecepcionFormPage } from './RecepcionFormPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderAt(path: string, state?: unknown) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: path, state }]}>
      <ToastProvider>
        <Routes>
          <Route path="/recepciones/nueva" element={<RecepcionFormPage />} />
          <Route path="/recepciones/:purchaseId" element={<p>Detalle de recepción</p>} />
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

const ORDER: PurchaseOrderDetailResponse = {
  id: 'po-1',
  company_id: 'c1',
  location_id: 'loc-1',
  supplier_id: 'sup-1',
  usuario_id: 'u-1',
  estado: 'enviada',
  fecha: '2026-08-20',
  created_at: '2026-08-20T10:00:00Z',
  updated_at: '2026-08-20T10:00:00Z',
  items: [
    { id: 'pi-1', purchase_order_id: 'po-1', ingredient_id: 'ing-1', cantidad_pedida: '20', costo_unitario_estimado: '500' },
  ],
}

function mockBackend(options: {
  existingPurchases?: PurchaseResponse[]
  purchaseDetailsById?: Record<string, PurchaseDetailResponse>
} = {}) {
  const state = { createdPayload: undefined as Record<string, unknown> | undefined }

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
    if (url.pathname === '/api/v1/purchase-orders/po-1' && method === 'GET') {
      return jsonResponse(ORDER)
    }
    if (url.pathname === '/api/v1/purchases' && method === 'GET') {
      const items = options.existingPurchases ?? []
      const body: Page<PurchaseResponse> = { items, total: items.length }
      return jsonResponse(body)
    }
    const detailMatch = url.pathname.match(/^\/api\/v1\/purchases\/([^/]+)$/)
    if (detailMatch && method === 'GET') {
      const detail = options.purchaseDetailsById?.[detailMatch[1]!]
      if (!detail) throw new Error(`purchase detail no mockeada: ${detailMatch[1]}`)
      return jsonResponse(detail)
    }
    if (url.pathname === '/api/v1/purchases' && method === 'POST') {
      state.createdPayload = JSON.parse(String(init?.body))
      return jsonResponse({ id: 'purchase-new', ...state.createdPayload }, 201)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('RecepcionFormPage', () => {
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

  it('sin orden: exige proveedor, fecha y al menos un ítem (local ya viene precargado con el activo)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()
    const user = userEvent.setup()

    renderAt('/recepciones/nueva')
    await waitFor(() => expect(screen.getByLabelText('Proveedor')).toBeInTheDocument())
    expect(screen.getByLabelText('Local')).toHaveValue('loc-1')

    await user.click(screen.getByRole('button', { name: 'Registrar recepción' }))

    expect(await screen.findByText('Debe seleccionar un proveedor')).toBeInTheDocument()
    expect(screen.getByText('La fecha es obligatoria')).toBeInTheDocument()
    expect(screen.getByText('La recepción debe tener al menos un ítem recibido')).toBeInTheDocument()
  })

  it('sin orden y sin local vacío explícito: también valida "Debe seleccionar un local"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()
    const user = userEvent.setup()

    renderAt('/recepciones/nueva')
    await waitFor(() => expect(screen.getByLabelText('Local')).toBeInTheDocument())

    await user.selectOptions(screen.getByLabelText('Local'), '')
    await user.click(screen.getByRole('button', { name: 'Registrar recepción' }))

    expect(await screen.findByText('Debe seleccionar un local')).toBeInTheDocument()
  })

  it('sin orden: local y proveedor son elegibles (alta libre)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend()

    renderAt('/recepciones/nueva')
    await waitFor(() => expect(screen.getByLabelText('Local')).toBeInTheDocument())

    expect(screen.getByLabelText('Local')).not.toBeDisabled()
    expect(screen.getByLabelText('Proveedor')).not.toBeDisabled()
  })

  it('sin orden: crea la recepción con los ítems cargados a mano y navega al detalle', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/recepciones/nueva')
    await waitFor(() => expect(screen.getByLabelText('Local')).toBeInTheDocument())

    await user.selectOptions(screen.getByLabelText('Local'), 'loc-1')
    await user.selectOptions(screen.getByLabelText('Proveedor'), 'sup-1')
    await user.type(screen.getByLabelText('Fecha'), '2026-08-31')
    await user.click(screen.getByRole('button', { name: 'Agregar ítem' }))
    await user.selectOptions(screen.getByLabelText('Ingrediente 1'), 'ing-1')
    await user.type(screen.getByLabelText('Cantidad recibida'), '10')
    await user.type(screen.getByLabelText('Costo unitario real'), '500')

    await user.click(screen.getByRole('button', { name: 'Registrar recepción' }))

    await waitFor(() => expect(backend.createdPayload).toBeDefined())
    expect(backend.createdPayload).toMatchObject({
      location_id: 'loc-1',
      supplier_id: 'sup-1',
      fecha: '2026-08-31',
      items: [{ ingredient_id: 'ing-1', cantidad_recibida: '10', costo_unitario_real: '500' }],
    })
    expect(backend.createdPayload).not.toHaveProperty('purchase_order_id')
    expect(await screen.findByText('Detalle de recepción')).toBeInTheDocument()
  })

  it('con orden preseleccionada: local y proveedor se autocompletan y quedan de solo lectura', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ existingPurchases: [] })

    renderAt('/recepciones/nueva', { purchaseOrderId: 'po-1' })

    await waitFor(() => expect(screen.getByLabelText('Local')).toHaveValue('loc-1'))
    expect(screen.getByLabelText('Local')).toBeDisabled()
    expect(screen.getByLabelText('Proveedor')).toHaveValue('sup-1')
    expect(screen.getByLabelText('Proveedor')).toBeDisabled()
  })

  it('con orden preseleccionada sin nada recibido todavía: pre-carga la línea pendiente completa como sugerencia', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({ existingPurchases: [] })

    renderAt('/recepciones/nueva', { purchaseOrderId: 'po-1' })

    await waitFor(() => expect(screen.getByLabelText('Ingrediente 1')).toHaveValue('ing-1'))
    expect(screen.getByLabelText('Cantidad recibida')).toHaveValue(20)
    expect(screen.getByLabelText('Costo unitario real')).toHaveValue(500)
  })

  it('con orden preseleccionada y recepción parcial previa: pre-carga solo el pendiente real (cruzando purchases existentes)', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const existingPurchase: PurchaseResponse = {
      id: 'purchase-1', purchase_order_id: 'po-1', company_id: 'c1', location_id: 'loc-1',
      supplier_id: 'sup-1', usuario_id: 'u-1', fecha: '2026-08-25', numero_documento: null,
      created_at: '2026-08-25T10:00:00Z', updated_at: '2026-08-25T10:00:00Z',
    }
    const existingDetail: PurchaseDetailResponse = {
      ...existingPurchase,
      items: [
        { id: 'ri-1', purchase_id: 'purchase-1', ingredient_id: 'ing-1', cantidad_recibida: '6', costo_unitario_real: '480', cantidad_devuelta: '0' },
      ],
    }
    mockBackend({
      existingPurchases: [existingPurchase],
      purchaseDetailsById: { 'purchase-1': existingDetail },
    })

    renderAt('/recepciones/nueva', { purchaseOrderId: 'po-1' })

    // Pedido 20, ya recibido 6 -> pendiente 14, no 20.
    await waitFor(() => expect(screen.getByLabelText('Cantidad recibida')).toHaveValue(14))
  })

  it('con orden preseleccionada: envía purchase_order_id en el payload', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend({ existingPurchases: [] })
    const user = userEvent.setup()

    renderAt('/recepciones/nueva', { purchaseOrderId: 'po-1' })
    await waitFor(() => expect(screen.getByLabelText('Cantidad recibida')).toHaveValue(20))

    await user.type(screen.getByLabelText('Fecha'), '2026-08-31')
    await user.click(screen.getByRole('button', { name: 'Registrar recepción' }))

    await waitFor(() => expect(backend.createdPayload).toBeDefined())
    expect(backend.createdPayload).toMatchObject({
      purchase_order_id: 'po-1',
      location_id: 'loc-1',
      supplier_id: 'sup-1',
      items: [{ ingredient_id: 'ing-1', cantidad_recibida: '20', costo_unitario_real: '500' }],
    })
  })
})
