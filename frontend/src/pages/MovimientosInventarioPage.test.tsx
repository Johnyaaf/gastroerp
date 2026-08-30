import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { IngredientResponse, IngredientStockResponse, InventoryMovementResponse, Page } from '@/api/types'
import { MovimientosInventarioPage } from './MovimientosInventarioPage'

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function renderPage() {
  return render(<MovimientosInventarioPage />)
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const PAN: IngredientResponse = { id: 'ing-1', company_id: 'c1', nombre: 'Pan de hamburguesa', unit_of_measure_id: 'uom-1', activo: true }
const QUESO: IngredientResponse = { id: 'ing-2', company_id: 'c1', nombre: 'Queso cheddar', unit_of_measure_id: 'uom-1', activo: true }

const STOCK_PAN_CENTRO: IngredientStockResponse = {
  id: 'stock-1',
  ingredient_id: 'ing-1',
  location_id: 'loc-1',
  stock_actual: '12.000',
  costo_promedio_ponderado: '1200.00',
  stock_minimo: '5.000',
}

const MOV_VENTA: InventoryMovementResponse = {
  id: 'mov-1',
  ingredient_stock_id: 'stock-1',
  tipo: 'VENTA_CONSUMO_RECETA',
  order_item_id: 'oi-1',
  purchase_receipt_item_id: null,
  inventory_count_item_id: null,
  cancellation_reason_id: null,
  movimiento_reversa_de_id: null,
  cantidad: '2.000',
  costo_unitario: '1200.00',
  stock_anterior: '14.000',
  stock_posterior: '12.000',
  usuario_id: 'u-1',
  observacion: null,
  created_at: '2026-08-20T15:30:00Z',
}

const MOV_MERMA: InventoryMovementResponse = {
  id: 'mov-2',
  ingredient_stock_id: 'stock-1',
  tipo: 'MERMA',
  order_item_id: null,
  purchase_receipt_item_id: null,
  inventory_count_item_id: null,
  cancellation_reason_id: 'cr-1',
  movimiento_reversa_de_id: null,
  cantidad: '1.000',
  costo_unitario: '1200.00',
  stock_anterior: '15.000',
  stock_posterior: '14.000',
  usuario_id: 'u-1',
  observacion: null,
  created_at: '2026-08-19T10:00:00Z',
}

function mockBackend() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
    const url = new URL(String(input))

    if (url.pathname === '/api/v1/ingredients') {
      const body: Page<IngredientResponse> = { items: [PAN, QUESO], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/ingredients/ing-1/stocks') {
      const body: Page<IngredientStockResponse> = { items: [STOCK_PAN_CENTRO], total: 1 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/inventory-movements') {
      const tipo = url.searchParams.get('tipo')
      const ingredientId = url.searchParams.get('ingredient_id')
      let items = [MOV_VENTA, MOV_MERMA]
      if (tipo) items = items.filter((m) => m.tipo === tipo)
      if (ingredientId && ingredientId !== 'ing-1') items = []
      const body: Page<InventoryMovementResponse> = { items, total: items.length }
      return jsonResponse(body)
    }

    throw new Error(`Ruta no mockeada: ${url.pathname}`)
  })
}

describe('MovimientosInventarioPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({
      locations: [
        { id: 'loc-1', nombre: 'Local Centro' },
        { id: 'loc-2', nombre: 'Local Norte' },
      ],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista los movimientos con stock_anterior/stock_posterior de cada fila', async () => {
    mockBackend()
    renderPage()

    const table = await screen.findByRole('table')
    await waitFor(() => expect(within(table).getAllByText('Consumo por venta')).toHaveLength(1))
    expect(within(table).getByText('Merma')).toBeInTheDocument()
    // 14.000 aparece dos veces a propósito: stock_posterior de la primera fila
    // y stock_anterior de la segunda — la cadena de movimientos es continua.
    expect(within(table).getAllByText('14.000')).toHaveLength(2)
    expect(within(table).getByText('12.000')).toBeInTheDocument()
    expect(within(table).getByText('15.000')).toBeInTheDocument()
  })

  it('sin filtro de ingrediente, la columna Ingrediente muestra "—" (gap real: el movimiento no trae ingredient_id propio)', async () => {
    mockBackend()
    renderPage()

    const table = await screen.findByRole('table')
    await waitFor(() => expect(within(table).getAllByText('Consumo por venta')).toHaveLength(1))
    expect(within(table).getAllByText('—').length).toBeGreaterThan(0)
  })

  it('filtrar por tipo (Merma) hace la request con tipo=MERMA y actualiza la lista', async () => {
    mockBackend()
    const user = userEvent.setup()
    renderPage()

    const table1 = await screen.findByRole('table')
    await waitFor(() => expect(within(table1).getAllByText('Consumo por venta')).toHaveLength(1))

    await user.selectOptions(screen.getByLabelText('Tipo'), 'MERMA')

    await waitFor(() => {
      const table = screen.getByRole('table')
      expect(within(table).queryByText('Consumo por venta')).not.toBeInTheDocument()
      expect(within(table).getByText('Merma')).toBeInTheDocument()
    })
  })

  it('filtrar por ingrediente resuelve el nombre del ingrediente y del local en cada fila', async () => {
    mockBackend()
    const user = userEvent.setup()
    renderPage()

    const table1 = await screen.findByRole('table')
    await waitFor(() => expect(within(table1).getAllByText('Consumo por venta')).toHaveLength(1))

    await user.selectOptions(screen.getByLabelText('Ingrediente'), 'ing-1')

    await waitFor(() => {
      const table = screen.getByRole('table')
      expect(within(table).getAllByText('Local Centro').length).toBeGreaterThan(0)
      expect(within(table).getAllByText('Pan de hamburguesa').length).toBeGreaterThan(0)
    })
  })

  it('filtrar por ingrediente sin movimientos para ese ingrediente muestra la lista vacía', async () => {
    mockBackend()
    const user = userEvent.setup()
    renderPage()

    const table = await screen.findByRole('table')
    await waitFor(() => expect(within(table).getAllByText('Consumo por venta')).toHaveLength(1))

    await user.selectOptions(screen.getByLabelText('Ingrediente'), 'ing-2')

    await waitFor(() => expect(screen.getByText('Sin movimientos para estos filtros')).toBeInTheDocument())
  })
})
