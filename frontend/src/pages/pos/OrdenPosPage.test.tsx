import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type {
  CancellationReasonResponse,
  CashSessionResponse,
  CategoryResponse,
  ModifierGroupResponse,
  OrderDetailResponse,
  OrderItemResponse,
  Page,
  PaymentMethodResponse,
  PaymentResponse,
  ProductModifierResponse,
  ProductResponse,
  ProductVariantResponse,
} from '@/api/types'
import { CatalogProvider } from './CatalogContext'
import { OrdenPosPage } from './OrdenPosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

/**
 * `OrdenPosPage` llama `useCashSession()` (Bloque 2 de Caja) — se mockea
 * acá en vez de envolver con `<CashSessionProvider>` real, mismo criterio
 * ya usado para `useAuth`: este archivo prueba `OrdenPosPage` aislado, no
 * el árbol completo de `PosLayout` (eso ya lo cubre `PosLayout.test.tsx`).
 * Default: turno abierto — es el único escenario en el que esta pantalla
 * es alcanzable en la práctica (el gate de Bloque 1 bloquea el resto).
 */
const mockUseCashSession = vi.hoisted(() => vi.fn())
vi.mock('./CashSessionContext', () => ({ useCashSession: mockUseCashSession }))

const OPEN_CASH_SESSION: CashSessionResponse = {
  id: 'cs-1',
  cash_register_id: 'cr-1',
  usuario_apertura_id: 'u1',
  fondo_inicial: '20000.00',
  abierta_en: '2026-08-17T08:00:00Z',
  cerrada_en: null,
  usuario_cierre_id: null,
  efectivo_esperado: null,
  efectivo_contado: null,
  diferencia: null,
  estado: 'abierta',
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

/** El renglón "Saldo pendiente" del panel de Cobro — necesario porque su
 * valor (ej. "$0.00") puede coincidir por texto con el de "Propina"
 * (siempre "$0.00" sin propina cargada), así que `screen.getByText` solo
 * ambiguo no alcanza para distinguirlos. */
function saldoPendienteRow(): HTMLElement {
  return screen.getByText('Saldo pendiente').closest('div') as HTMLElement
}

function renderAt(orderId: string) {
  return render(
    <MemoryRouter initialEntries={[`/pos/ordenes/${orderId}`]}>
      <ToastProvider>
        <CatalogProvider>
          <Routes>
            <Route path="/pos/ordenes/:orderId" element={<OrdenPosPage />} />
            <Route path="/pos" element={<p>vista-de-mesas</p>} />
          </Routes>
        </CatalogProvider>
      </ToastProvider>
    </MemoryRouter>,
  )
}

const CATEGORY: CategoryResponse = {
  id: 'cat-1',
  company_id: 'c1',
  parent_id: null,
  nombre: 'Comidas',
  orden: 1,
  activo: true,
}

const PRODUCT_SIMPLE: ProductResponse = {
  id: 'prod-simple',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Papas fritas',
  sku: 'PF1',
  precio_venta: '2000.00',
  tiene_receta: false,
  requiere_preparacion: true,
  activo: true,
  disponible: true,
}

const PRODUCT_VARIANT: ProductResponse = {
  id: 'prod-variant',
  company_id: 'c1',
  category_id: 'cat-1',
  kitchen_station_id: null,
  nombre: 'Gaseosa',
  sku: 'GAS1',
  precio_venta: '1500.00',
  tiene_receta: false,
  requiere_preparacion: false,
  activo: true,
  disponible: true,
}

const VARIANT_CHICA: ProductVariantResponse = {
  id: 'var-chica',
  product_id: 'prod-variant',
  nombre: 'Chica',
  precio_venta_override: null,
  sku: null,
  kitchen_station_id: null,
  recipe_id: null,
  activo: true,
}

const VARIANT_GRANDE: ProductVariantResponse = {
  id: 'var-grande',
  product_id: 'prod-variant',
  nombre: 'Grande',
  precio_venta_override: '2000.00',
  sku: null,
  kitchen_station_id: null,
  recipe_id: null,
  activo: true,
}

function makeItem(overrides: Partial<OrderItemResponse>): OrderItemResponse {
  return {
    id: 'item-x',
    order_id: 'order-1',
    product_id: PRODUCT_SIMPLE.id,
    product_variant_id: null,
    cantidad: '1.00',
    precio_unitario: '2000.00',
    estado: 'nuevo',
    recipe_id: null,
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    comentario: null,
    modifiers: [],
    enviado_a_cocina_en: null,
    en_preparacion_en: null,
    listo_en: null,
    entregado_en: null,
    cancelado_en: null,
    created_at: '2026-08-17T12:00:00Z',
    updated_at: '2026-08-17T12:00:00Z',
    ...overrides,
  }
}

function makeOrder(items: OrderItemResponse[], overrides: Partial<OrderDetailResponse> = {}): OrderDetailResponse {
  return {
    id: 'order-1',
    company_id: 'c1',
    location_id: 'loc-1',
    table_id: 'tbl-1',
    tipo: 'mesa',
    numero_diario: 5,
    estado_servicio: 'abierta',
    usuario_id: 'u1',
    total: '0.00',
    descuento_total: '0.00',
    propina_total: '0.00',
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    anulada_en: null,
    anulada_por: null,
    created_at: '2026-08-17T12:00:00Z',
    updated_at: '2026-08-17T12:00:00Z',
    items,
    payments: [],
    ...overrides,
  }
}

function makePayment(overrides: Partial<PaymentResponse> = {}): PaymentResponse {
  return {
    id: 'pay-1',
    order_id: 'order-1',
    cash_session_id: OPEN_CASH_SESSION.id,
    payment_method_id: 'pm-efectivo',
    pos_terminal_id: null,
    usuario_id: 'u1',
    monto: '2000.00',
    monto_recibido: '2000.00',
    vuelto: '0.00',
    propina: '0.00',
    numero_operacion: null,
    codigo_autorizacion: null,
    referencia_transferencia: null,
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    anulado: false,
    anulado_en: null,
    anulado_por: null,
    created_at: '2026-08-17T12:00:00Z',
    updated_at: '2026-08-17T12:00:00Z',
    ...overrides,
  }
}

const PAYMENT_METHOD_EFECTIVO: PaymentMethodResponse = {
  id: 'pm-efectivo',
  company_id: 'c1',
  nombre: 'Efectivo',
  tipo: 'efectivo',
  activo: true,
}

const PAYMENT_METHOD_TARJETA: PaymentMethodResponse = {
  id: 'pm-tarjeta',
  company_id: 'c1',
  nombre: 'Tarjeta',
  tipo: 'tarjeta',
  activo: true,
}

const CANCELLATION_REASONS: CancellationReasonResponse[] = [
  { id: 'reason-1', codigo: 'ERROR_PEDIDO', nombre: 'Error al tomar el pedido' },
]

interface MockOptions {
  products?: ProductResponse[]
  order: OrderDetailResponse
  productModifierGroups?: Record<string, ProductModifierResponse[]>
  productVariants?: Record<string, ProductVariantResponse[]>
  /** ids de ítem para los que send-to-kitchen debe fallar (409 simulado). */
  sendToKitchenFailFor?: string[]
  paymentMethods?: PaymentMethodResponse[]
  /** Fuerza que POST /orders/{id}/close devuelva este 422, sin importar el
   * cuadre calculado — simula que el backend (única autoridad real) discrepa
   * del cálculo optimista del cliente, ej. por un cambio entre el último
   * refetch y el click (§9: nunca se confía en el cliente para esto). */
  forceCloseError?: string
}

function mockBackend(options: MockOptions) {
  const products = options.products ?? [PRODUCT_SIMPLE, PRODUCT_VARIANT]
  const productVariants = options.productVariants ?? {
    [PRODUCT_VARIANT.id]: [VARIANT_CHICA, VARIANT_GRANDE],
  }
  const productModifierGroups = options.productModifierGroups ?? {}
  const failIds = new Set(options.sendToKitchenFailFor ?? [])
  const paymentMethods = options.paymentMethods ?? [PAYMENT_METHOD_EFECTIVO, PAYMENT_METHOD_TARJETA]
  let currentOrder: OrderDetailResponse = options.order
  const calls: { method: string; pathname: string; body?: unknown }[] = []
  let nextItemId = 1
  let nextPaymentId = 1

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined
    calls.push({ method, pathname: url.pathname, body })

    if (url.pathname === '/api/v1/products' && method === 'GET') {
      return jsonResponse({ items: products, total: products.length } satisfies Page<ProductResponse>)
    }
    if (url.pathname === '/api/v1/categories' && method === 'GET') {
      return jsonResponse({ items: [CATEGORY], total: 1 } satisfies Page<CategoryResponse>)
    }
    if (url.pathname === '/api/v1/modifier-groups' && method === 'GET') {
      return jsonResponse({ items: [], total: 0 } satisfies Page<ModifierGroupResponse>)
    }
    if (url.pathname === '/api/v1/cancellation-reasons' && method === 'GET') {
      return jsonResponse(CANCELLATION_REASONS)
    }
    if (url.pathname === '/api/v1/payment-methods' && method === 'GET') {
      return jsonResponse(
        { items: paymentMethods, total: paymentMethods.length } satisfies Page<PaymentMethodResponse>,
      )
    }

    const variantsMatch = /^\/api\/v1\/products\/([^/]+)\/variants$/.exec(url.pathname)
    if (variantsMatch && method === 'GET') {
      const items = productVariants[variantsMatch[1]!] ?? []
      return jsonResponse({ items, total: items.length } satisfies Page<ProductVariantResponse>)
    }

    const productGroupsMatch = /^\/api\/v1\/products\/([^/]+)\/modifier-groups$/.exec(url.pathname)
    if (productGroupsMatch && method === 'GET') {
      return jsonResponse(productModifierGroups[productGroupsMatch[1]!] ?? [])
    }

    if (url.pathname === `/api/v1/orders/${currentOrder.id}` && method === 'GET') {
      return jsonResponse(currentOrder)
    }

    if (url.pathname === `/api/v1/orders/${currentOrder.id}/items` && method === 'POST') {
      const created = makeItem({
        id: `item-new-${nextItemId++}`,
        product_id: body?.product_id as string,
        product_variant_id: (body?.product_variant_id as string | null) ?? null,
        cantidad: body?.cantidad as string,
        comentario: (body?.comentario as string | null) ?? null,
        modifiers: ((body?.modifier_ids as string[] | undefined) ?? []).map((id) => ({
          modifier_id: id,
          precio_adicional: '0.00',
        })),
      })
      currentOrder = { ...currentOrder, items: [...currentOrder.items, created] }
      return jsonResponse(created, 201)
    }

    const sendMatch = /^\/api\/v1\/orders\/[^/]+\/items\/([^/]+)\/send-to-kitchen$/.exec(url.pathname)
    if (sendMatch && method === 'POST') {
      const itemId = sendMatch[1]!
      if (failIds.has(itemId)) {
        return jsonResponse({ detail: 'El ítem ya fue enviado a cocina' }, 409)
      }
      currentOrder = {
        ...currentOrder,
        items: currentOrder.items.map((item) =>
          item.id === itemId ? { ...item, estado: 'recibido' } : item,
        ),
      }
      const updated = currentOrder.items.find((item) => item.id === itemId)!
      return jsonResponse(updated)
    }

    const cancelItemMatch = /^\/api\/v1\/orders\/[^/]+\/items\/([^/]+)\/cancel$/.exec(url.pathname)
    if (cancelItemMatch && method === 'POST') {
      const itemId = cancelItemMatch[1]!
      currentOrder = {
        ...currentOrder,
        items: currentOrder.items.map((item) =>
          item.id === itemId
            ? {
                ...item,
                estado: 'cancelado',
                cancellation_reason_id: body?.cancellation_reason_id as string,
                cancelacion_detalle: (body?.cancelacion_detalle as string | null) ?? null,
              }
            : item,
        ),
      }
      const updated = currentOrder.items.find((item) => item.id === itemId)!
      return jsonResponse(updated)
    }

    const deliverMatch = /^\/api\/v1\/orders\/[^/]+\/items\/([^/]+)\/deliver$/.exec(url.pathname)
    if (deliverMatch && method === 'POST') {
      const itemId = deliverMatch[1]!
      currentOrder = {
        ...currentOrder,
        items: currentOrder.items.map((item) =>
          item.id === itemId ? { ...item, estado: 'entregado' } : item,
        ),
      }
      const updated = currentOrder.items.find((item) => item.id === itemId)!
      return jsonResponse(updated)
    }

    if (url.pathname === `/api/v1/orders/${currentOrder.id}/cancel` && method === 'POST') {
      currentOrder = {
        ...currentOrder,
        estado_servicio: 'anulada',
        cancellation_reason_id: body?.cancellation_reason_id as string,
        cancelacion_detalle: (body?.cancelacion_detalle as string | null) ?? null,
      }
      return jsonResponse(currentOrder)
    }

    // Cobro (Bloque 2 de Caja) — misma aritmética de cuadre que el backend
    // real (`domain/cash/calculations.py`), para poder ejercitar pago
    // parcial + pago que completa el saldo, y el 422 de cuadre no exacto,
    // con datos que realmente se comportan como el contrato real.
    if (url.pathname === `/api/v1/orders/${currentOrder.id}/payments` && method === 'POST') {
      const paymentMethodId = body?.payment_method_id as string
      const montoRecibido = Number(body?.monto_recibido)
      const propina = Number(body?.propina ?? 0)
      const pm = paymentMethods.find((m) => m.id === paymentMethodId)
      const esEfectivo = pm?.tipo === 'efectivo'
      const activeSum = currentOrder.payments
        .filter((p) => !p.anulado)
        .reduce((acc, p) => acc + Number(p.monto), 0)
      const saldoPendiente = Number(currentOrder.total) - activeSum

      if (saldoPendiente <= 0) {
        return jsonResponse({ detail: 'La orden ya está totalmente pagada' }, 422)
      }
      if (!esEfectivo && montoRecibido > saldoPendiente) {
        return jsonResponse(
          { detail: `El monto excede el saldo pendiente de la orden ($${saldoPendiente})` },
          422,
        )
      }
      const monto = esEfectivo ? Math.min(montoRecibido, saldoPendiente) : montoRecibido
      const vuelto = esEfectivo ? montoRecibido - monto : 0
      const created = makePayment({
        id: `pay-new-${nextPaymentId++}`,
        payment_method_id: paymentMethodId,
        monto: monto.toFixed(2),
        monto_recibido: montoRecibido.toFixed(2),
        vuelto: vuelto.toFixed(2),
        propina: propina.toFixed(2),
      })
      currentOrder = { ...currentOrder, payments: [...currentOrder.payments, created] }
      return jsonResponse(created, 201)
    }

    const voidMatch = /^\/api\/v1\/orders\/[^/]+\/payments\/([^/]+)\/void$/.exec(url.pathname)
    if (voidMatch && method === 'POST') {
      const paymentId = voidMatch[1]!
      currentOrder = {
        ...currentOrder,
        payments: currentOrder.payments.map((p) =>
          p.id === paymentId
            ? {
                ...p,
                anulado: true,
                anulado_en: '2026-08-17T13:00:00Z',
                anulado_por: 'u1',
                cancellation_reason_id: body?.cancellation_reason_id as string,
                cancelacion_detalle: (body?.cancelacion_detalle as string | null) ?? null,
              }
            : p,
        ),
      }
      const updated = currentOrder.payments.find((p) => p.id === paymentId)!
      return jsonResponse(updated)
    }

    if (url.pathname === `/api/v1/orders/${currentOrder.id}/close` && method === 'POST') {
      if (options.forceCloseError) {
        return jsonResponse({ detail: options.forceCloseError }, 422)
      }
      const activeSum = currentOrder.payments
        .filter((p) => !p.anulado)
        .reduce((acc, p) => acc + Number(p.monto), 0)
      const saldo = Number(currentOrder.total) - activeSum
      if (saldo > 0) {
        return jsonResponse({ detail: `Faltan $${saldo} para cuadrar el total de la orden` }, 422)
      }
      if (saldo < 0) {
        return jsonResponse({ detail: `Hay un excedente de $${-saldo} sobre el total de la orden` }, 422)
      }
      currentOrder = { ...currentOrder, estado_servicio: 'cerrada' }
      return jsonResponse(currentOrder)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return { calls, getCurrentOrder: () => currentOrder }
}

describe('OrdenPosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseCashSession.mockReturnValue({
      loading: false,
      error: null,
      openSession: OPEN_CASH_SESSION,
      reload: vi.fn(),
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('tocar un producto simple (sin variantes ni modificadores) lo agrega directo, sin modal', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({ order: makeOrder([]) })
    const user = userEvent.setup()

    renderAt('order-1')

    await screen.findByText('Papas fritas')
    await user.click(screen.getByRole('button', { name: /Papas fritas/ }))

    await waitFor(() => expect(screen.getByText(/^1× Papas fritas/)).toBeInTheDocument())
    const createCall = calls.find((c) => c.pathname === '/api/v1/orders/order-1/items' && c.method === 'POST')
    expect(createCall?.body).toMatchObject({ product_id: 'prod-simple', cantidad: '1', product_variant_id: null })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('producto con variantes abre el mini-selector; no deja confirmar sin elegir una', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({ order: makeOrder([]) })
    const user = userEvent.setup()

    renderAt('order-1')

    await screen.findByText('Gaseosa')
    await user.click(screen.getByRole('button', { name: /Gaseosa/ }))

    const dialog = await screen.findByRole('dialog')
    const confirmButton = within(dialog).getByRole('button', { name: 'Agregar' })
    expect(confirmButton).toBeDisabled()

    await user.click(within(dialog).getByRole('button', { name: /Grande/ }))
    expect(confirmButton).not.toBeDisabled()
    await user.click(confirmButton)

    await waitFor(() => expect(screen.getByText('1× Gaseosa')).toBeInTheDocument())
    expect(screen.getByText(/· Grande/)).toBeInTheDocument()
    const createCall = calls.find((c) => c.pathname === '/api/v1/orders/order-1/items' && c.method === 'POST')
    expect(createCall?.body).toMatchObject({ product_id: 'prod-variant', product_variant_id: 'var-grande' })
  })

  it('CatalogLookup con producto faltante del catálogo: fallback legible, no rompe la pantalla', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const ghostItem = makeItem({ id: 'item-ghost', product_id: 'prod-eliminado', estado: 'nuevo' })
    mockBackend({ order: makeOrder([ghostItem]) })

    renderAt('order-1')

    expect(await screen.findByText(/1.00× Producto no disponible/)).toBeInTheDocument()
  })

  it('envío a cocina por lote con fallo parcial: refresca desde backend y muestra qué falló', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const itemOk = makeItem({ id: 'item-ok', product_id: PRODUCT_SIMPLE.id, estado: 'nuevo' })
    const itemFail = makeItem({ id: 'item-fail', product_id: PRODUCT_SIMPLE.id, estado: 'nuevo' })
    mockBackend({ order: makeOrder([itemOk, itemFail]), sendToKitchenFailFor: ['item-fail'] })
    const user = userEvent.setup()

    renderAt('order-1')

    const sendButton = await screen.findByRole('button', { name: /Enviar a cocina \(2\)/ })
    await user.click(sendButton)

    await waitFor(() => expect(screen.getByText('Enviados a cocina: 1 de 2 — 1 fallaron')).toBeInTheDocument())
    expect(screen.getByText(/El ítem ya fue enviado a cocina/)).toBeInTheDocument()

    // Nunca se asume éxito total: el ítem que sí se pudo enviar refleja
    // "Recibido" (estado real devuelto por el backend tras el refetch), el
    // que falló sigue en "Nuevo".
    const badges = screen.getAllByText(/Nuevo|Recibido/)
    expect(badges.map((b) => b.textContent)).toEqual(expect.arrayContaining(['Recibido', 'Nuevo']))
  })

  it('cancelar un ítem en nuevo pide motivo y lo cancela', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const item = makeItem({ id: 'item-1', product_id: PRODUCT_SIMPLE.id, estado: 'nuevo' })
    const { calls } = mockBackend({ order: makeOrder([item]) })
    const user = userEvent.setup()

    renderAt('order-1')

    await screen.findByText(/1.00× Papas fritas/)
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))

    const dialog = await screen.findByRole('dialog')
    await screen.findByText('Error al tomar el pedido')
    await user.selectOptions(within(dialog).getByLabelText('Motivo'), 'reason-1')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar cancelación' }))

    await waitFor(() => expect(screen.getByText('Cancelado')).toBeInTheDocument())
    const cancelCall = calls.find((c) => c.pathname === '/api/v1/orders/order-1/items/item-1/cancel')
    expect(cancelCall?.body).toMatchObject({ cancellation_reason_id: 'reason-1' })
  })

  it('sin order_items.manage: no puede agregar productos, ni enviar a cocina, ni cancelar ítems', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'orders.view' })
    const item = makeItem({ id: 'item-1', product_id: PRODUCT_SIMPLE.id, estado: 'nuevo' })
    mockBackend({ order: makeOrder([item]) })

    renderAt('order-1')

    await screen.findByText('Papas fritas')
    expect(screen.getByRole('button', { name: /Papas fritas/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Enviar a cocina/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancelar' })).not.toBeInTheDocument()
  })

  it('entrega (listo→entregado): con order_items.deliver, marca el ítem entregado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'order_items.deliver' })
    const item = makeItem({ id: 'item-listo', product_id: PRODUCT_SIMPLE.id, estado: 'listo' })
    const { calls } = mockBackend({ order: makeOrder([item]) })
    const user = userEvent.setup()

    renderAt('order-1')

    await user.click(await screen.findByRole('button', { name: 'Marcar entregado' }))

    await waitFor(() => expect(screen.getByText('Entregado')).toBeInTheDocument())
    expect(
      calls.some((c) => c.pathname === '/api/v1/orders/order-1/items/item-listo/deliver' && c.method === 'POST'),
    ).toBe(true)
  })

  describe('permisos de cancelación por tramo (§O)', () => {
    function fourTramoOrder() {
      return makeOrder([
        makeItem({ id: 'item-nuevo', estado: 'nuevo' }),
        makeItem({ id: 'item-recibido', estado: 'recibido' }),
        makeItem({ id: 'item-prep', estado: 'en_preparacion' }),
        makeItem({ id: 'item-listo', estado: 'listo' }),
      ])
    }

    it('COCINA (solo order_items.update_kitchen_status): sin ningún botón de cancelar, entregar ni anular', async () => {
      mockUseAuth.mockReturnValue({
        hasPermission: (code: string) => code === 'order_items.update_kitchen_status',
      })
      mockBackend({ order: fourTramoOrder() })

      renderAt('order-1')

      await screen.findByText('Papas fritas')
      expect(screen.queryAllByRole('button', { name: 'Cancelar' })).toHaveLength(0)
      expect(screen.queryByRole('button', { name: 'Marcar entregado' })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Anular orden' })).not.toBeInTheDocument()
    })

    it('GARZÓN/CAJERO (manage + deliver, sin cancel_in_progress): cancela nuevo/recibido, no en_preparacion/listo, sin anular orden', async () => {
      mockUseAuth.mockReturnValue({
        hasPermission: (code: string) =>
          ['orders.create', 'orders.view', 'order_items.manage', 'order_items.deliver'].includes(code),
      })
      mockBackend({ order: fourTramoOrder() })

      renderAt('order-1')

      await screen.findByText('Papas fritas')
      expect(screen.queryAllByRole('button', { name: 'Cancelar' })).toHaveLength(2)
      expect(screen.getByRole('button', { name: 'Marcar entregado' })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Anular orden' })).not.toBeInTheDocument()
    })

    it('GERENTE/ADMIN (todos los permisos): cancela cualquier tramo y puede anular la orden', async () => {
      mockUseAuth.mockReturnValue({ hasPermission: () => true })
      mockBackend({ order: fourTramoOrder() })

      renderAt('order-1')

      await screen.findByText('Papas fritas')
      expect(screen.queryAllByRole('button', { name: 'Cancelar' })).toHaveLength(4)
      expect(screen.getByRole('button', { name: 'Marcar entregado' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Anular orden' })).toBeInTheDocument()
    })
  })

  it('anular orden (orders.cancel): pide motivo, anula y navega de vuelta a Mesas', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const item = makeItem({ id: 'item-1', product_id: PRODUCT_SIMPLE.id, estado: 'nuevo' })
    const { calls } = mockBackend({ order: makeOrder([item]) })
    const user = userEvent.setup()

    renderAt('order-1')

    await user.click(await screen.findByRole('button', { name: 'Anular orden' }))

    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveAccessibleName('Anular orden')
    await user.selectOptions(within(dialog).getByLabelText('Motivo'), 'reason-1')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar anulación' }))

    await waitFor(() => expect(screen.getByText('vista-de-mesas')).toBeInTheDocument())
    const cancelCall = calls.find((c) => c.pathname === '/api/v1/orders/order-1/cancel' && c.method === 'POST')
    expect(cancelCall?.body).toMatchObject({ cancellation_reason_id: 'reason-1' })
  })

  // --------------------------------------------------------------------
  // Cobro (09_FRONTEND_MODULE_03_SPEC.md §7.3/§7.4, Bloque 2)
  // --------------------------------------------------------------------

  describe('anulación de pago — permisos exhaustivos por rol y estado de la orden', () => {
    it.each([
      {
        label: 'servida + payments.void (CAJERO/GERENTE/ADMIN): Anular visible',
        estado: 'servida',
        perms: ['payments.void'],
        expectVisible: true,
      },
      {
        label: 'servida sin payments.void (GARZÓN/COCINA/BODEGA): Anular oculto',
        estado: 'servida',
        perms: [] as string[],
        expectVisible: false,
      },
      {
        label: 'cerrada + payments.void_after_close (ADMIN): Anular visible',
        estado: 'cerrada',
        perms: ['payments.void_after_close'],
        expectVisible: true,
      },
      {
        label: 'cerrada + payments.void sin .void_after_close (GERENTE): Anular oculto, no solo deshabilitado',
        estado: 'cerrada',
        perms: ['payments.void'],
        expectVisible: false,
      },
      {
        label: 'cerrada sin ningún permiso de anulación (CAJERO/GARZÓN): Anular oculto',
        estado: 'cerrada',
        perms: [] as string[],
        expectVisible: false,
      },
    ])('$label', async ({ estado, perms, expectVisible }) => {
      mockUseAuth.mockReturnValue({ hasPermission: (code: string) => perms.includes(code) })
      const payment = makePayment({ id: 'pay-1', monto: '2000.00' })
      mockBackend({
        order: makeOrder([], { estado_servicio: estado, total: '2000.00', payments: [payment] }),
      })

      renderAt('order-1')

      await screen.findByText('Efectivo')
      if (expectVisible) {
        expect(screen.getByRole('button', { name: 'Anular' })).toBeInTheDocument()
      } else {
        expect(screen.queryByRole('button', { name: 'Anular' })).not.toBeInTheDocument()
      }
    })

    it('un pago ya anulado nunca muestra "Anular", sin importar el permiso', async () => {
      mockUseAuth.mockReturnValue({ hasPermission: () => true })
      const payment = makePayment({ id: 'pay-1', monto: '2000.00', anulado: true, anulado_en: '2026-08-17T13:00:00Z' })
      mockBackend({
        order: makeOrder([], { estado_servicio: 'servida', total: '2000.00', payments: [payment] }),
      })

      renderAt('order-1')

      await screen.findByText('Efectivo')
      expect(screen.getByText('Anulado')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Anular' })).not.toBeInTheDocument()
    })
  })

  it('pago parcial seguido de pago que completa el saldo: llega a $0.00 y habilita Cerrar orden', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['payments.create', 'orders.close'].includes(code),
    })
    mockBackend({ order: makeOrder([], { estado_servicio: 'servida', total: '10000.00' }) })
    const user = userEvent.setup()

    renderAt('order-1')

    expect(await screen.findByRole('button', { name: 'Cerrar orden' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Cobrar' }))
    let dialog = await screen.findByRole('dialog', { name: 'Registrar pago' })
    const montoInput = await within(dialog).findByLabelText('Monto recibido')
    await user.clear(montoInput)
    await user.type(montoInput, '4000')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar pago' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(within(saldoPendienteRow()).getByText('$6000.00')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cerrar orden' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Cobrar' }))
    dialog = await screen.findByRole('dialog', { name: 'Registrar pago' })
    const montoInput2 = await within(dialog).findByLabelText('Monto recibido')
    // Prellenado con el saldo pendiente real (post-refetch), editable.
    expect(montoInput2).toHaveValue(6000)
    await user.click(within(dialog).getByRole('button', { name: 'Registrar pago' }))

    await waitFor(() => expect(within(saldoPendienteRow()).getByText('$0.00')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Cerrar orden' })).toBeEnabled()
  })

  it('cierre rechazado por cuadre no exacto: muestra el detail real del backend tal cual, sin interpretarlo', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['payments.create', 'orders.close'].includes(code),
    })
    const payment = makePayment({ id: 'pay-1', monto: '10000.00' })
    mockBackend({
      order: makeOrder([], { estado_servicio: 'servida', total: '10000.00', payments: [payment] }),
      forceCloseError: 'Faltan $6000 para cuadrar el total de la orden',
    })
    const user = userEvent.setup()

    renderAt('order-1')

    const closeButton = await screen.findByRole('button', { name: 'Cerrar orden' })
    expect(closeButton).toBeEnabled()
    await user.click(closeButton)

    await waitFor(() =>
      expect(screen.getByText('Faltan $6000 para cuadrar el total de la orden')).toBeInTheDocument(),
    )
  })

  it('vuelto: no se muestra hasta que el backend responde, y coincide exactamente con lo que devuelve', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['payments.create', 'orders.close'].includes(code),
    })
    mockBackend({ order: makeOrder([], { estado_servicio: 'servida', total: '10000.00' }) })
    const user = userEvent.setup()

    renderAt('order-1')

    await user.click(await screen.findByRole('button', { name: 'Cobrar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Registrar pago' })
    const montoInput = await within(dialog).findByLabelText('Monto recibido')
    await user.clear(montoInput)
    await user.type(montoInput, '15000')

    // Antes de enviar: ningún vuelto calculado/mostrado en el cliente.
    expect(screen.queryByText(/Vuelto/)).not.toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Registrar pago' }))

    await waitFor(() => expect(screen.getByText('Vuelto a entregar: $5000.00')).toBeInTheDocument())
  })

  it('Cobrar no aparece sin turno de caja abierto (CashSessionContext)', async () => {
    mockUseCashSession.mockReturnValue({ loading: false, error: null, openSession: null, reload: vi.fn() })
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['payments.create', 'orders.close'].includes(code),
    })
    mockBackend({ order: makeOrder([], { estado_servicio: 'servida', total: '10000.00' }) })

    renderAt('order-1')

    await screen.findByText('Cobro')
    expect(screen.queryByRole('button', { name: 'Cobrar' })).not.toBeInTheDocument()
  })
})
