import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { listPurchaseOrders, listPurchases } from '@/api/resources'
import type { PurchaseResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useSupplierLookup } from '@/hooks/useSupplierLookup'
import { useApiResource } from '@/hooks/useApiResource'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { formatDate } from '@/lib/datetime'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

/**
 * Lista de Recepciones (12_MODULE_05_SPEC.md v1.2 §D, §H;
 * 13_FRONTEND_MODULE_05_SPEC.md §F.3, Bloque 3): proveedor/local resueltos
 * (`SupplierLookup` + `LocationContext`), fecha, número de documento, y la
 * orden de compra vinculada — resuelta a su fecha (identificador legible
 * más cercano que tiene una orden, sin número propio en el modelo) o "Sin
 * orden" si `purchase_order_id` es null (D3, ya confirmado).
 */
export function RecepcionesPage() {
  const { locations } = useActiveLocation()
  const locationNameById = new Map(locations.map((location) => [location.id, location.nombre]))
  const { supplierNameById } = useSupplierLookup()

  const purchaseOrdersResource = useApiResource(() => listPurchaseOrders({ limit: 200 }), true)
  const purchaseOrderById = new Map(
    (purchaseOrdersResource.data?.items ?? []).map((order) => [order.id, order]),
  )

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listPurchases,
    { enabled: true },
  )

  const columns: Column<PurchaseResponse>[] = [
    {
      key: 'proveedor',
      header: 'Proveedor',
      render: (row) => supplierNameById.get(row.supplier_id) ?? '—',
    },
    { key: 'local', header: 'Local', render: (row) => locationNameById.get(row.location_id) ?? '—' },
    { key: 'fecha', header: 'Fecha', render: (row) => formatDate(row.fecha) },
    {
      key: 'numero_documento',
      header: 'N° de documento',
      render: (row) => row.numero_documento ?? '—',
    },
    {
      key: 'orden',
      header: 'Orden de compra',
      render: (row) => {
        if (!row.purchase_order_id) return <span className="text-gray-500">Sin orden</span>
        const order = purchaseOrderById.get(row.purchase_order_id)
        return (
          <Link to={`/ordenes-compra/${row.purchase_order_id}`} className="text-brand-700 hover:underline">
            {order ? `Orden del ${formatDate(order.fecha)}` : 'Ver orden'}
          </Link>
        )
      },
    },
    {
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end">
          <Link
            to={`/recepciones/${row.id}`}
            className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-100"
          >
            Ver
          </Link>
        </div>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recepciones"
        description="Recepciones de compras registradas, con y sin orden de compra previa."
        action={
          <PermissionGuard permission="purchases.manage">
            <Link
              to="/recepciones/nueva"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva recepción
            </Link>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando recepciones…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las recepciones."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay recepciones registradas"
          description="Crea la primera para activar el stock y el costo promedio ponderado."
          action={
            <PermissionGuard permission="purchases.manage">
              <Link
                to="/recepciones/nueva"
                className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                Crear la primera
              </Link>
            </PermissionGuard>
          }
        />
      )}

      {!loading && !error && total > 0 && (
        <DataTable
          columns={columns}
          rows={items}
          getRowKey={(row) => row.id}
          pagination={{ page, pageSize, totalItems: total, onPageChange }}
        />
      )}
    </div>
  )
}
