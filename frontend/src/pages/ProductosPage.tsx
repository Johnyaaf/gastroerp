import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateProduct,
  deactivateProduct,
  listCategories,
  listKitchenStations,
  listProducts,
  toggleProductAvailability,
} from '@/api/resources'
import type { ProductResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { totalPages as computeTotalPages } from '@/lib/pagination'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const PAGE_SIZE = 50
// GET /products solo soporta category_id server-side — estación,
// disponibilidad y estado no tienen filtro real en el backend, así que se
// pide el máximo real (200, MAX_LIMIT del backend) ya acotado por categoría
// cuando aplica, y se filtra/pagina el resto en el cliente (mismo patrón que
// Usuarios en Bloque 2).
const FETCH_ALL_LIMIT = 200
const DEBOUNCE_MS = 350

type DisponibleFilter = 'all' | 'true' | 'false'
type EstadoFilter = 'all' | 'true' | 'false'

/**
 * Lista de productos (05_FRONTEND_MODULE_01_SPEC.md §2.8, antes del
 * detalle): filtros por categoría (real, server-side), estación,
 * disponibilidad y estado (client-side, ver nota arriba), búsqueda por
 * nombre/SKU con debounce. El toggle de disponibilidad es inline y
 * optimista (cambia visualmente antes de la respuesta del backend, revierte
 * si falla) — coincide con que esa acción no genera auditoría (§J).
 */
export function ProductosPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('products.manage')

  const [categoryFilter, setCategoryFilter] = useState('')
  const [stationFilter, setStationFilter] = useState('')
  const [disponibleFilter, setDisponibleFilter] = useState<DisponibleFilter>('all')
  const [estadoFilter, setEstadoFilter] = useState<EstadoFilter>('all')
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(searchInput.trim().toLowerCase()), DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  const categoriesResource = useApiResource(() => listCategories({ limit: 200 }), true)
  const categories = useMemo(() => categoriesResource.data?.items ?? [], [categoriesResource.data])
  const categoryNameById = useMemo(() => new Map(categories.map((c) => [c.id, c.nombre])), [categories])

  const stationsResource = useApiResource(() => listKitchenStations({ limit: 200 }), true)
  const stations = useMemo(() => stationsResource.data?.items ?? [], [stationsResource.data])
  const stationNameById = useMemo(() => new Map(stations.map((s) => [s.id, s.nombre])), [stations])

  const productsResource = useApiResource(
    () => listProducts({ limit: FETCH_ALL_LIMIT, offset: 0, category_id: categoryFilter || undefined }),
    true,
    [categoryFilter],
  )

  // Copia local editable para poder aplicar el toggle optimista de
  // disponibilidad sin esperar un refetch completo.
  const [products, setProducts] = useState<ProductResponse[]>([])
  useEffect(() => {
    if (productsResource.data) setProducts(productsResource.data.items)
  }, [productsResource.data])

  const [page, setPage] = useState(1)
  useEffect(() => {
    setPage(1)
  }, [stationFilter, disponibleFilter, estadoFilter, search])

  const filteredProducts = useMemo(
    () =>
      products.filter(
        (p) =>
          (!stationFilter || p.kitchen_station_id === stationFilter) &&
          (disponibleFilter === 'all' || p.disponible === (disponibleFilter === 'true')) &&
          (estadoFilter === 'all' || p.activo === (estadoFilter === 'true')) &&
          (!search || p.nombre.toLowerCase().includes(search) || p.sku.toLowerCase().includes(search)),
      ),
    [products, stationFilter, disponibleFilter, estadoFilter, search],
  )
  const pageRows = filteredProducts.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  const [confirmTarget, setConfirmTarget] = useState<ProductResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  async function handleToggleDisponible(product: ProductResponse) {
    const previous = product.disponible
    setProducts((prev) => prev.map((p) => (p.id === product.id ? { ...p, disponible: !previous } : p)))
    try {
      const updated = await toggleProductAvailability(product.id)
      setProducts((prev) => prev.map((p) => (p.id === product.id ? updated : p)))
    } catch (err) {
      setProducts((prev) => prev.map((p) => (p.id === product.id ? { ...p, disponible: previous } : p)))
      const message = err instanceof ApiError ? err.message : 'No se pudo cambiar la disponibilidad.'
      toast.error(message)
    }
  }

  async function handleConfirmDeactivate() {
    if (!confirmTarget) return
    setDeactivating(true)
    try {
      const updated = await deactivateProduct(confirmTarget.id)
      setProducts((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el producto.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(product: ProductResponse) {
    try {
      const updated = await activateProduct(product.id)
      setProducts((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
      toast.success(`"${product.nombre}" fue activado.`)
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el producto.'
      toast.error(message)
    }
  }

  const columns: Column<ProductResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'sku', header: 'SKU', render: (row) => row.sku },
    { key: 'categoria', header: 'Categoría', render: (row) => categoryNameById.get(row.category_id) ?? '—' },
    { key: 'precio', header: 'Precio', render: (row) => `$${row.precio_venta}` },
    {
      key: 'estacion',
      header: 'Estación',
      render: (row) => (row.kitchen_station_id ? (stationNameById.get(row.kitchen_station_id) ?? '—') : '—'),
    },
    {
      key: 'disponible',
      header: 'Disponible',
      render: (row) =>
        canManage ? (
          <button
            type="button"
            onClick={() => handleToggleDisponible(row)}
            aria-label={`Alternar disponibilidad de ${row.nombre}`}
            className="cursor-pointer"
          >
            <StatusBadge kind="disponible" value={row.disponible} />
          </button>
        ) : (
          <StatusBadge kind="disponible" value={row.disponible} />
        ),
    },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
  ]

  if (canManage) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end gap-2">
          <Link
            to={`/productos/${row.id}`}
            className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-100"
          >
            Editar
          </Link>
          {row.activo ? (
            <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmTarget(row)}>
              Desactivar
            </Button>
          ) : (
            <Button type="button" variant="ghost" size="sm" onClick={() => handleActivate(row)}>
              Activar
            </Button>
          )}
        </div>
      ),
    })
  }

  const loading = productsResource.loading || categoriesResource.loading || stationsResource.loading
  const error = productsResource.error || categoriesResource.error || stationsResource.error

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Productos"
        description="Catálogo de venta de la empresa."
        action={
          <PermissionGuard permission="products.manage">
            <Link
              to="/productos/nuevo"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo producto
            </Link>
          </PermissionGuard>
        }
      />

      {!loading && !error && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Input
            label="Buscar"
            placeholder="Nombre o SKU…"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
          <Select
            label="Categoría"
            value={categoryFilter}
            onChange={(event) => setCategoryFilter(event.target.value)}
            options={[{ value: '', label: 'Todas' }, ...categories.map((c) => ({ value: c.id, label: c.nombre }))]}
          />
          <Select
            label="Estación"
            value={stationFilter}
            onChange={(event) => setStationFilter(event.target.value)}
            options={[{ value: '', label: 'Todas' }, ...stations.map((s) => ({ value: s.id, label: s.nombre }))]}
          />
          <Select
            label="Disponibilidad"
            value={disponibleFilter}
            onChange={(event) => setDisponibleFilter(event.target.value as DisponibleFilter)}
            options={[
              { value: 'all', label: 'Todas' },
              { value: 'true', label: 'Disponible' },
              { value: 'false', label: 'No disponible' },
            ]}
          />
          <Select
            label="Estado"
            value={estadoFilter}
            onChange={(event) => setEstadoFilter(event.target.value as EstadoFilter)}
            options={[
              { value: 'all', label: 'Todos' },
              { value: 'true', label: 'Activo' },
              { value: 'false', label: 'Inactivo' },
            ]}
          />
        </div>
      )}

      {loading && <LoadingState label="Cargando productos…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los productos."
          action={
            <Button variant="secondary" onClick={productsResource.reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && filteredProducts.length === 0 && (
        <EmptyState
          title={products.length === 0 ? 'Todavía no hay productos configurados' : 'Ningún producto coincide con los filtros'}
          description={products.length === 0 ? 'Crea el primero para empezar a vender.' : undefined}
          action={
            products.length === 0 ? (
              <PermissionGuard permission="products.manage">
                <Link
                  to="/productos/nuevo"
                  className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                >
                  Crear el primero
                </Link>
              </PermissionGuard>
            ) : undefined
          }
        />
      )}

      {!loading && !error && filteredProducts.length > 0 && (
        <DataTable
          columns={columns}
          rows={pageRows}
          getRowKey={(row) => row.id}
          pagination={{
            page,
            pageSize: PAGE_SIZE,
            totalItems: filteredProducts.length,
            onPageChange: (nextPage) =>
              setPage(Math.min(Math.max(1, nextPage), computeTotalPages(filteredProducts.length, PAGE_SIZE))),
          }}
        />
      )}

      <ConfirmDialog
        open={confirmTarget !== null}
        title="Desactivar producto"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de poder venderse nuevamente desde el POS.`
            : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  )
}
