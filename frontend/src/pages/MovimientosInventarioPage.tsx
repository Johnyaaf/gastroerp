import { useEffect, useMemo, useState } from 'react'
import { ApiError } from '@/api/client'
import { listIngredientStocks, listIngredients, listInventoryMovements } from '@/api/resources'
import type { InventoryMovementResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useApiResource } from '@/hooks/useApiResource'
import { toLimitOffset } from '@/lib/pagination'
import { formatDateTime } from '@/lib/datetime'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const PAGE_SIZE = 50

const TIPO_LABELS: Record<string, string> = {
  COMPRA: 'Compra',
  VENTA_CONSUMO_RECETA: 'Consumo por venta',
  MERMA: 'Merma',
  AJUSTE_POSITIVO: 'Ajuste positivo',
  AJUSTE_NEGATIVO: 'Ajuste negativo',
  INVENTARIO_FISICO: 'Inventario físico',
  DEVOLUCION_COMPRA: 'Devolución a proveedor',
  DEVOLUCION_VENTA: 'Devolución de venta',
  TRANSFER_OUT: 'Transferencia (salida)',
  TRANSFER_IN: 'Transferencia (entrada)',
}

/**
 * Pantalla Movimientos de inventario (10_MODULE_04_SPEC.md §E.6;
 * 11_FRONTEND_MODULE_04_SPEC.md §E.6, Bloque 3): trazabilidad de solo
 * lectura de `inventory_movements` — sin ninguna acción de escritura manual
 * (ese endpoint no existe a propósito, igual que el stock de §E.5).
 *
 * Gap real de contrato (verificado contra el OpenAPI, no se resuelve acá
 * porque tocaría el backend, fuera de alcance de un bloque de frontend):
 * `InventoryMovementResponse` no trae `ingredient_id`/`location_id` propios,
 * solo `ingredient_stock_id`. Por eso "Ingrediente"/"Local" solo se resuelven
 * cuando el filtro correspondiente está activo (viene trivialmente de la
 * selección) — sin filtro, se muestra "—" en vez de inventar una resolución
 * que el contrato no permite hacer de forma confiable.
 */
export function MovimientosInventarioPage() {
  const { locations } = useActiveLocation()
  const locationNameById = useMemo(() => new Map(locations.map((l) => [l.id, l.nombre])), [locations])

  const ingredientsResource = useApiResource(() => listIngredients({ limit: 200 }), true)
  const ingredients = useMemo(() => ingredientsResource.data?.items ?? [], [ingredientsResource.data])
  const ingredientNameById = useMemo(() => new Map(ingredients.map((i) => [i.id, i.nombre])), [ingredients])

  const [ingredientFilter, setIngredientFilter] = useState('')
  const [locationFilter, setLocationFilter] = useState('')
  const [tipoFilter, setTipoFilter] = useState('')
  const [fechaDesde, setFechaDesde] = useState('')
  const [fechaHasta, setFechaHasta] = useState('')

  // Único uso posible del contrato real para resolver "Local" cuando el
  // filtro activo es por ingrediente (no por local): trae los stocks del
  // ingrediente filtrado por local y arma `ingredient_stock_id -> location_id`.
  const stocksForIngredientResource = useApiResource(
    () => listIngredientStocks(ingredientFilter, { limit: 200 }),
    ingredientFilter !== '',
    [ingredientFilter],
  )
  const locationIdByStockId = useMemo(() => {
    const map = new Map<string, string>()
    for (const stock of stocksForIngredientResource.data?.items ?? []) map.set(stock.id, stock.location_id)
    return map
  }, [stocksForIngredientResource.data])

  const [page, setPage] = useState(1)
  const [reloadToken, setReloadToken] = useState(0)
  const [listState, setListState] = useState<{
    items: InventoryMovementResponse[]
    total: number
    loading: boolean
    error: 'forbidden' | 'failed' | null
  }>({ items: [], total: 0, loading: true, error: null })

  useEffect(() => {
    setPage(1)
  }, [ingredientFilter, locationFilter, tipoFilter, fechaDesde, fechaHasta])

  useEffect(() => {
    let cancelled = false
    setListState((prev) => ({ ...prev, loading: true, error: null }))
    const { limit, offset } = toLimitOffset(page, PAGE_SIZE)
    listInventoryMovements({
      ingredient_id: ingredientFilter || undefined,
      location_id: locationFilter || undefined,
      tipo: tipoFilter || undefined,
      fecha_desde: fechaDesde || undefined,
      fecha_hasta: fechaHasta || undefined,
      limit,
      offset,
    })
      .then((result) => {
        if (!cancelled) setListState({ items: result.items, total: result.total, loading: false, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const isForbidden = error instanceof ApiError && error.status === 403
        setListState({ items: [], total: 0, loading: false, error: isForbidden ? 'forbidden' : 'failed' })
      })
    return () => {
      cancelled = true
    }
  }, [ingredientFilter, locationFilter, tipoFilter, fechaDesde, fechaHasta, page, reloadToken])

  function reload() {
    setReloadToken((token) => token + 1)
  }

  function resolveLocation(row: InventoryMovementResponse): string {
    if (locationFilter) return locationNameById.get(locationFilter) ?? '—'
    if (ingredientFilter) {
      const locationId = locationIdByStockId.get(row.ingredient_stock_id)
      return locationId ? (locationNameById.get(locationId) ?? '—') : '—'
    }
    return '—'
  }

  const columns: Column<InventoryMovementResponse>[] = [
    { key: 'fecha', header: 'Fecha', render: (row) => formatDateTime(row.created_at) },
    { key: 'ingrediente', header: 'Ingrediente', render: () => (ingredientFilter ? (ingredientNameById.get(ingredientFilter) ?? '—') : '—') },
    { key: 'local', header: 'Local', render: resolveLocation },
    { key: 'tipo', header: 'Tipo', render: (row) => TIPO_LABELS[row.tipo] ?? row.tipo },
    { key: 'cantidad', header: 'Cantidad', render: (row) => row.cantidad },
    { key: 'stock_anterior', header: 'Stock anterior', render: (row) => row.stock_anterior },
    { key: 'stock_posterior', header: 'Stock posterior', render: (row) => row.stock_posterior },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Movimientos de inventario"
        description="Trazabilidad de solo lectura de cada movimiento de stock — sin ajustes manuales desde acá."
      />

      <div className="flex flex-wrap items-end gap-4">
        <div className="w-56">
          <Select
            label="Ingrediente"
            value={ingredientFilter}
            onChange={(event) => setIngredientFilter(event.target.value)}
            options={[{ value: '', label: 'Todos' }, ...ingredients.map((i) => ({ value: i.id, label: i.nombre }))]}
          />
        </div>
        <div className="w-48">
          <Select
            label="Local"
            value={locationFilter}
            onChange={(event) => setLocationFilter(event.target.value)}
            options={[{ value: '', label: 'Todos' }, ...locations.map((l) => ({ value: l.id, label: l.nombre }))]}
          />
        </div>
        <div className="w-56">
          <Select
            label="Tipo"
            value={tipoFilter}
            onChange={(event) => setTipoFilter(event.target.value)}
            options={[{ value: '', label: 'Todos' }, ...Object.entries(TIPO_LABELS).map(([value, label]) => ({ value, label }))]}
          />
        </div>
        <div className="w-40">
          <Input
            label="Desde"
            type="date"
            value={fechaDesde}
            onChange={(event) => setFechaDesde(event.target.value)}
          />
        </div>
        <div className="w-40">
          <Input
            label="Hasta"
            type="date"
            value={fechaHasta}
            onChange={(event) => setFechaHasta(event.target.value)}
          />
        </div>
      </div>

      {listState.loading && listState.items.length === 0 && <LoadingState label="Cargando movimientos…" />}

      {!listState.loading && listState.error && (
        <ErrorState
          description="No se pudieron cargar los movimientos de inventario."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!listState.loading && !listState.error && listState.total === 0 && (
        <EmptyState
          title="Sin movimientos para estos filtros"
          description="Probá ajustar el rango de fechas o quitar algún filtro."
        />
      )}

      {!listState.loading && !listState.error && listState.total > 0 && (
        <DataTable
          columns={columns}
          rows={listState.items}
          getRowKey={(row) => row.id}
          pagination={{ page, pageSize: PAGE_SIZE, totalItems: listState.total, onPageChange: setPage }}
        />
      )}
    </div>
  )
}
