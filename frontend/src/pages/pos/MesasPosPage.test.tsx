import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { OrderDetailResponse, OrderResponse, Page, TableResponse } from '@/api/types'
import { MesasPosPage } from './MesasPosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function OrderStub() {
  const { orderId } = useParams<{ orderId: string }>()
  return <p>detalle-de-orden:{orderId}</p>
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/pos']}>
      <ToastProvider>
        <Routes>
          <Route path="/pos" element={<MesasPosPage />} />
          <Route path="/pos/ordenes/:orderId" element={<OrderStub />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const MESA_LIBRE: TableResponse = {
  id: 'tbl-1',
  location_id: 'loc-1',
  numero: 1,
  nombre: null,
  zona: 'Salón',
  capacidad: 4,
  posicion_x: null,
  posicion_y: null,
  estado: 'libre',
  activo: true,
}

const MESA_OCUPADA: TableResponse = {
  id: 'tbl-2',
  location_id: 'loc-1',
  numero: 2,
  nombre: null,
  zona: 'Salón',
  capacidad: 2,
  posicion_x: null,
  posicion_y: null,
  estado: 'ocupada',
  activo: true,
}

const ORDEN_MESA_2: OrderResponse = {
  id: 'order-existing',
  company_id: 'c1',
  location_id: 'loc-1',
  table_id: 'tbl-2',
  tipo: 'mesa',
  numero_diario: 7,
  estado_servicio: 'abierta',
  usuario_id: 'u1',
  total: '5000.00',
  descuento_total: '0.00',
  propina_total: '0.00',
  cancellation_reason_id: null,
  cancelacion_detalle: null,
  anulada_en: null,
  anulada_por: null,
  created_at: '2026-08-17T00:00:00Z',
  updated_at: '2026-08-17T00:00:00Z',
}

function mockBackend(options: {
  tables?: TableResponse[]
  ordersByEstado?: Partial<Record<string, OrderResponse[]>>
  onCreateOrder?: (body: Record<string, unknown>) => Response
}) {
  let tables = options.tables ?? [MESA_LIBRE, MESA_OCUPADA]
  let ordersByEstado = options.ordersByEstado ?? { abierta: [ORDEN_MESA_2] }
  const calls: { method: string; pathname: string; search: URLSearchParams; body?: unknown }[] = []

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    calls.push({
      method,
      pathname: url.pathname,
      search: url.searchParams,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    })

    if (url.pathname === '/api/v1/tables' && method === 'GET') {
      return jsonResponse({ items: tables, total: tables.length } satisfies Page<TableResponse>)
    }
    if (url.pathname === '/api/v1/orders' && method === 'GET') {
      const estado = url.searchParams.get('estado') ?? ''
      return jsonResponse(
        { items: ordersByEstado[estado] ?? [], total: (ordersByEstado[estado] ?? []).length } satisfies Page<OrderResponse>,
      )
    }
    if (url.pathname === '/api/v1/orders' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      if (options.onCreateOrder) return options.onCreateOrder(body)
      const created: OrderDetailResponse = {
        id: 'order-new',
        company_id: 'c1',
        location_id: body.location_id as string,
        table_id: (body.table_id as string | undefined) ?? null,
        tipo: body.tipo as string,
        numero_diario: 9,
        estado_servicio: 'abierta',
        usuario_id: 'u1',
        total: '0.00',
        descuento_total: '0.00',
        propina_total: '0.00',
        cancellation_reason_id: null,
        cancelacion_detalle: null,
        anulada_en: null,
        anulada_por: null,
        created_at: '2026-08-17T00:00:00Z',
        updated_at: '2026-08-17T00:00:00Z',
        items: [],
        payments: [],
      }
      return jsonResponse(created, 201)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return {
    calls,
    /** Simula lo que hace el backend al anular una orden de mesa: libera la
     * mesa (`table.estado -> libre`) y la orden deja de aparecer en
     * cualquiera de los tres estados "activos" — mismo efecto que produciría
     * un refetch real tras `POST /orders/{id}/cancel`. */
    simulateOrderCancelled(tableId: string) {
      tables = tables.map((t) => (t.id === tableId ? { ...t, estado: 'libre' } : t))
      ordersByEstado = {}
    },
  }
}

describe('MesasPosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('muestra mesas libres/ocupadas correlacionadas con su orden activa, y el tile de venta mostrador', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend({})

    renderPage()

    expect(await screen.findByText('Mesa 1')).toBeInTheDocument()
    expect(screen.getByText('Libre')).toBeInTheDocument()
    expect(screen.getByText('Mesa 2')).toBeInTheDocument()
    expect(screen.getByText('Ocupada · #7')).toBeInTheDocument()
    expect(screen.getByText('Venta mostrador')).toBeInTheDocument()
  })

  it('tocar una mesa libre crea la orden (POST con table_id) y navega al detalle', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({})
    const user = userEvent.setup()

    renderPage()
    await screen.findByText('Mesa 1')

    await user.click(screen.getByRole('button', { name: /Mesa 1/ }))

    await waitFor(() => expect(screen.getByText('detalle-de-orden:order-new')).toBeInTheDocument())
    const createCall = calls.find((c) => c.pathname === '/api/v1/orders' && c.method === 'POST')
    expect(createCall?.body).toMatchObject({ tipo: 'mesa', table_id: 'tbl-1', location_id: 'loc-1' })
    expect(typeof (createCall?.body as { client_request_id?: string })?.client_request_id).toBe('string')
  })

  it('tocar una mesa ocupada navega directo a su orden ya correlacionada, sin crear una nueva', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({})
    const user = userEvent.setup()

    renderPage()
    await screen.findByText('Mesa 2')

    await user.click(screen.getByRole('button', { name: /Mesa 2/ }))

    await waitFor(() => expect(screen.getByText('detalle-de-orden:order-existing')).toBeInTheDocument())
    expect(calls.some((c) => c.pathname === '/api/v1/orders' && c.method === 'POST')).toBe(false)
  })

  it('tocar "Venta mostrador" crea la orden sin table_id', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({})
    const user = userEvent.setup()

    renderPage()
    await screen.findByText('Venta mostrador')

    await user.click(screen.getByRole('button', { name: /Venta mostrador/ }))

    await waitFor(() => expect(screen.getByText('detalle-de-orden:order-new')).toBeInTheDocument())
    const createCall = calls.find((c) => c.pathname === '/api/v1/orders' && c.method === 'POST')
    expect(createCall?.body).toMatchObject({ tipo: 'mostrador' })
    expect((createCall?.body as { table_id?: string } | undefined)?.table_id).toBeUndefined()
  })

  it('409 real (mesa ya ocupada por otro dispositivo): muestra el detail, refresca la grilla, sin reintento automático', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({
      onCreateOrder: () => jsonResponse({ detail: 'La mesa ya está ocupada' }, 409),
    })
    const user = userEvent.setup()

    renderPage()
    await screen.findByText('Mesa 1')

    await user.click(screen.getByRole('button', { name: /Mesa 1/ }))

    expect(await screen.findByRole('status')).toHaveTextContent('La mesa ya está ocupada')

    const postCalls = calls.filter((c) => c.pathname === '/api/v1/orders' && c.method === 'POST')
    expect(postCalls).toHaveLength(1) // sin reintento automático

    const tableRefetches = calls.filter((c) => c.pathname === '/api/v1/tables' && c.method === 'GET')
    expect(tableRefetches.length).toBeGreaterThanOrEqual(2) // carga inicial + refresco tras el 409
  })

  it('el polling refresca la grilla automáticamente', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { calls } = mockBackend({})

    renderPage()
    await vi.waitFor(() => expect(screen.getByText('Mesa 1')).toBeInTheDocument())

    const initialTableCalls = calls.filter((c) => c.pathname === '/api/v1/tables').length

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000)
    })

    await vi.waitFor(() => {
      const nowCalls = calls.filter((c) => c.pathname === '/api/v1/tables').length
      expect(nowCalls).toBeGreaterThan(initialTableCalls)
    })

    vi.useRealTimers()
  })

  it('sin orders.create no puede abrir una mesa libre ni "Venta mostrador", pero sí ver una ocupada', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'orders.view' })
    const { calls } = mockBackend({})
    const user = userEvent.setup()

    renderPage()
    await screen.findByText('Mesa 1')

    expect(screen.getByRole('button', { name: /Mesa 1/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Venta mostrador/ })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: /Mesa 2/ }))
    await waitFor(() => expect(screen.getByText('detalle-de-orden:order-existing')).toBeInTheDocument())
    expect(calls.some((c) => c.pathname === '/api/v1/orders' && c.method === 'POST')).toBe(false)
  })

  it('anular una orden libera la mesa visualmente: el siguiente poll la muestra Libre en vez de Ocupada', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const { simulateOrderCancelled } = mockBackend({})

    renderPage()
    await vi.waitFor(() => expect(screen.getByText('Ocupada · #7')).toBeInTheDocument())

    // Bloque 3 (Detalle de Orden): "Anular orden" -> POST /orders/{id}/cancel
    // -> el backend libera la mesa y la orden deja de estar activa. Acá se
    // simula ese resultado en el backend y se confirma que el próximo ciclo
    // de polling (mismo mecanismo ya probado arriba) lo refleja sin que la
    // Vista de Mesas necesite ningún código nuevo para esto — ya lee
    // `table.estado` en cada refetch.
    simulateOrderCancelled('tbl-2')

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000)
    })

    await vi.waitFor(() => {
      expect(screen.queryByText('Ocupada · #7')).not.toBeInTheDocument()
      expect(screen.getAllByText('Libre')).toHaveLength(2)
    })

    vi.useRealTimers()
  })
})
