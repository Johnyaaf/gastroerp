import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { listPurchaseOrders } from '@/api/resources'
import type { PurchaseOrderResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useSupplierLookup } from '@/hooks/useSupplierLookup'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { formatDate } from '@/lib/datetime'
import { Button } from '@/components/ui/Button'
import { PurchaseOrderStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

/**
 * Lista de Órdenes de Compra (12_MODULE_05_SPEC.md v1.2 §D, §H;
 * 13_FRONTEND_MODULE_05_SPEC.md §F.2, Bloque 2): proveedor/local resueltos
 * (`SupplierLookup` + `LocationContext`), estado con badge de 5 colores,
 * fecha. Sin filtros propios en esta lista — §F.2 solo pide estas 4
 * columnas, no se inventan filtros adicionales no pedidos.
 */
export function OrdenesCompraPage() {
  const { locations } = useActiveLocation()
  const locationNameById = new Map(locations.map((location) => [location.id, location.nombre]))
  const { supplierNameById } = useSupplierLookup()

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listPurchaseOrders,
    { enabled: true },
  )

  const columns: Column<PurchaseOrderResponse>[] = [
    {
      key: 'proveedor',
      header: 'Proveedor',
      render: (row) => supplierNameById.get(row.supplier_id) ?? '—',
    },
    { key: 'local', header: 'Local', render: (row) => locationNameById.get(row.location_id) ?? '—' },
    { key: 'estado', header: 'Estado', render: (row) => <PurchaseOrderStatusBadge estado={row.estado} /> },
    { key: 'fecha', header: 'Fecha', render: (row) => formatDate(row.fecha) },
    {
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end">
          <Link
            to={`/ordenes-compra/${row.id}`}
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
        title="Órdenes de compra"
        description="Pedidos a proveedores, con seguimiento de lo pedido vs. lo recibido."
        action={
          <PermissionGuard permission="purchase_orders.manage">
            <Link
              to="/ordenes-compra/nueva"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva orden
            </Link>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando órdenes de compra…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las órdenes de compra."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay órdenes de compra"
          description="Crea la primera para empezar a pedirle a un proveedor."
          action={
            <PermissionGuard permission="purchase_orders.manage">
              <Link
                to="/ordenes-compra/nueva"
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
