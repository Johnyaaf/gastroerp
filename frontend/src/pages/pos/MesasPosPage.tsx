import { useCallback, useEffect, useState } from 'react'
import { Store } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { ApiError } from '@/api/client'
import { createOrder, listOrders, listTables } from '@/api/resources'
import type { OrderResponse, TableResponse } from '@/api/types'
import { ACTIVE_ORDER_SERVICE_STATES } from '@/lib/orderStates'
import { generateClientRequestId } from '@/lib/uuid'
import { useInterval } from '@/hooks/useInterval'
import { useToast } from '@/components/ui/Toast'
import { Badge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'
import { Button } from '@/components/ui/Button'

const POLL_MS = 6000

/**
 * Vista de Mesas (07_FRONTEND_MODULE_02_SPEC.md §E.1): punto de entrada del
 * POS. Correlaciona mesa↔orden activa 100% en el cliente (decisión D4,
 * backend no lo resuelve) cruzando `GET /tables` con `GET /orders` filtrado
 * por los tres estados "activos" (abierta/en_preparacion/servida) — una
 * mesa `ocupada` sin orden activa correlacionada (dato inconsistente
 * transitorio) no navega a ningún lado, se trata como no tappable.
 */
export function MesasPosPage() {
  const { hasPermission } = useAuth()
  const { selectedLocationId } = useActiveLocation()
  const toast = useToast()
  const navigate = useNavigate()
  const canCreate = hasPermission('orders.create')

  const [tables, setTables] = useState<TableResponse[]>([])
  const [ordersByTableId, setOrdersByTableId] = useState<Map<string, OrderResponse>>(new Map())
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'forbidden' | 'failed' | null>(null)
  const [openingId, setOpeningId] = useState<string | null>(null)

  const fetchAll = useCallback(async () => {
    if (!selectedLocationId) return
    try {
      const [tablesPage, ...orderPages] = await Promise.all([
        listTables({ location_id: selectedLocationId, limit: 200 }),
        ...ACTIVE_ORDER_SERVICE_STATES.map((estado) =>
          listOrders({ location_id: selectedLocationId, estado, limit: 200 }),
        ),
      ])
      const map = new Map<string, OrderResponse>()
      for (const page of orderPages) {
        for (const order of page.items) {
          if (order.table_id) map.set(order.table_id, order)
        }
      }
      setTables(tablesPage.items)
      setOrdersByTableId(map)
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 403 ? 'forbidden' : 'failed')
    } finally {
      setLoading(false)
    }
  }, [selectedLocationId])

  useEffect(() => {
    setLoading(true)
    void fetchAll()
  }, [fetchAll])

  useInterval(fetchAll, selectedLocationId ? POLL_MS : null)

  async function handleTapTable(table: TableResponse) {
    if (openingId) return
    const correlated = ordersByTableId.get(table.id)

    if (table.estado === 'ocupada') {
      if (correlated) navigate(`/pos/ordenes/${correlated.id}`)
      return
    }
    if (table.estado !== 'libre' || !canCreate || !selectedLocationId) return

    setOpeningId(table.id)
    try {
      const order = await createOrder({
        client_request_id: generateClientRequestId(),
        location_id: selectedLocationId,
        tipo: 'mesa',
        table_id: table.id,
      })
      navigate(`/pos/ordenes/${order.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        toast.error(err.message || 'La mesa ya está ocupada')
        void fetchAll()
      } else {
        toast.error(err instanceof ApiError ? err.message : 'No se pudo abrir la mesa')
      }
    } finally {
      setOpeningId(null)
    }
  }

  async function handleTapMostrador() {
    if (openingId || !canCreate || !selectedLocationId) return
    setOpeningId('mostrador')
    try {
      const order = await createOrder({
        client_request_id: generateClientRequestId(),
        location_id: selectedLocationId,
        tipo: 'mostrador',
      })
      navigate(`/pos/ordenes/${order.id}`)
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo crear la venta de mostrador')
    } finally {
      setOpeningId(null)
    }
  }

  if (!selectedLocationId) {
    return (
      <EmptyState
        title="No tenés un local asignado"
        description="Pedile a un administrador que te asigne al menos un local para poder operar el POS."
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Mesas" description="Tocá una mesa libre para abrir una orden, o una ocupada para verla." />

      {loading && tables.length === 0 && <LoadingState label="Cargando mesas…" />}

      {!loading && error && (
        <ErrorState
          description={
            error === 'forbidden'
              ? 'No tenés permiso para ver las órdenes de este local.'
              : 'No se pudieron cargar las mesas.'
          }
          action={
            <Button variant="secondary" onClick={() => void fetchAll()}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
          <button
            type="button"
            onClick={() => void handleTapMostrador()}
            disabled={!canCreate || openingId !== null}
            className="flex min-h-28 flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-brand-300 bg-brand-50 p-4 text-brand-700 transition-colors hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Store className="h-6 w-6" aria-hidden="true" />
            <span className="text-sm font-semibold">Venta mostrador</span>
            {openingId === 'mostrador' && <span className="text-xs">Abriendo…</span>}
          </button>

          {tables.map((table) => (
            <TableTile
              key={table.id}
              table={table}
              order={ordersByTableId.get(table.id)}
              tappable={
                table.estado === 'ocupada'
                  ? Boolean(ordersByTableId.get(table.id))
                  : table.estado === 'libre' && canCreate
              }
              opening={openingId === table.id}
              disabled={openingId !== null}
              onTap={() => void handleTapTable(table)}
            />
          ))}
        </div>
      )}

      {!loading && !error && tables.length === 0 && (
        <EmptyState
          title="Este local todavía no tiene mesas configuradas"
          description="Podés seguir operando con Venta mostrador, o pedirle a un administrador que configure mesas en Mesas (panel administrativo)."
        />
      )}
    </div>
  )
}

function TableTile({
  table,
  order,
  tappable,
  opening,
  disabled,
  onTap,
}: {
  table: TableResponse
  order: OrderResponse | undefined
  tappable: boolean
  opening: boolean
  disabled: boolean
  onTap: () => void
}) {
  return (
    <button
      type="button"
      onClick={onTap}
      disabled={!tappable || disabled}
      className="flex min-h-28 flex-col items-center justify-center gap-2 rounded-lg border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-300 hover:bg-brand-50 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:border-gray-200 disabled:hover:bg-white"
    >
      <span className="text-sm font-semibold text-gray-900">Mesa {table.numero}</span>
      {table.zona && <span className="text-xs text-gray-500">{table.zona}</span>}
      <TableStateBadge table={table} order={order} />
      {opening && <span className="text-xs text-gray-500">Abriendo…</span>}
    </button>
  )
}

function TableStateBadge({ table, order }: { table: TableResponse; order: OrderResponse | undefined }) {
  if (table.estado === 'libre') return <Badge tone="success">Libre</Badge>
  if (table.estado === 'ocupada') {
    return <Badge tone="warning">{order ? `Ocupada · #${order.numero_diario}` : 'Ocupada'}</Badge>
  }
  // reservada/en_pago: sin uso operativo en este módulo (§E.1) — se
  // muestran si aparecen, sin ninguna acción asociada.
  return <Badge tone="neutral">{table.estado.charAt(0).toUpperCase() + table.estado.slice(1)}</Badge>
}
