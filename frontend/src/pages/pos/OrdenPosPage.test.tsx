import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { OrderDetailResponse } from '@/api/types'
import { OrdenPosPage } from './OrdenPosPage'

function renderAt(orderId: string) {
  return render(
    <MemoryRouter initialEntries={[`/pos/ordenes/${orderId}`]}>
      <Routes>
        <Route path="/pos/ordenes/:orderId" element={<OrdenPosPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const ORDEN: OrderDetailResponse = {
  id: 'order-1',
  company_id: 'c1',
  location_id: 'loc-1',
  table_id: 'tbl-1',
  tipo: 'mesa',
  numero_diario: 12,
  estado_servicio: 'abierta',
  usuario_id: 'u1',
  total: '8500.00',
  descuento_total: '0.00',
  propina_total: '0.00',
  cancellation_reason_id: null,
  cancelacion_detalle: null,
  anulada_en: null,
  anulada_por: null,
  created_at: '2026-08-17T12:30:00Z',
  updated_at: '2026-08-17T12:30:00Z',
  items: [
    {
      id: 'item-1',
      order_id: 'order-1',
      product_id: 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
      product_variant_id: null,
      cantidad: '2.00',
      precio_unitario: '3500.00',
      estado: 'nuevo',
      recipe_id: null,
      cancellation_reason_id: null,
      cancelacion_detalle: null,
      comentario: 'Sin cebolla',
      modifiers: [],
      enviado_a_cocina_en: null,
      en_preparacion_en: null,
      listo_en: null,
      entregado_en: null,
      cancelado_en: null,
      created_at: '2026-08-17T12:30:00Z',
      updated_at: '2026-08-17T12:30:00Z',
    },
  ],
}

describe('OrdenPosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('muestra número diario, estado, total e ítems de la orden', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/orders/order-1') return jsonResponse(ORDEN)
      throw new Error('no mockeado')
    })

    renderAt('order-1')

    expect(await screen.findByText('Orden #12')).toBeInTheDocument()
    expect(screen.getByText('Mesa')).toBeInTheDocument()
    expect(screen.getByText('Abierta')).toBeInTheDocument()
    expect(screen.getByText('$8500.00')).toBeInTheDocument()
    expect(screen.getByText(/2.00× producto aaaaaaaa/)).toBeInTheDocument()
    expect(screen.getByText('Sin cebolla')).toBeInTheDocument()
    expect(screen.getByText('Nuevo')).toBeInTheDocument()
  })

  it('orden inexistente/otra empresa: muestra error con link de vuelta a Mesas', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => jsonResponse({ detail: 'Orden no encontrada' }, 404))

    renderAt('order-ajena')

    expect(await screen.findByText('No se pudo cargar la orden.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver a Mesas' })).toHaveAttribute('href', '/pos')
  })

  it('orden sin ítems muestra el estado vacío', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => jsonResponse({ ...ORDEN, items: [] }))

    renderAt('order-1')

    await waitFor(() => expect(screen.getByText('Esta orden todavía no tiene ítems')).toBeInTheDocument())
  })
})
