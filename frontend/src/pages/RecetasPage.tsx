import { useCallback, useEffect, useMemo, useState } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import { listProducts, listRecipes } from '@/api/resources'
import type { RecipeResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { toLimitOffset } from '@/lib/pagination'
import { formatDateTime } from '@/lib/datetime'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Select'
import { RecipeStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { RecipeFormDrawer } from '@/components/recipes/RecipeFormDrawer'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const PAGE_SIZE = 50

type DrawerState = { mode: 'create' } | { mode: 'edit'; recipe: RecipeResponse } | { mode: 'view'; recipe: RecipeResponse } | null

/**
 * Pantalla Recetas (10_MODULE_04_SPEC.md §E.2, §H; 11_FRONTEND_MODULE_04_SPEC.md
 * §E.2, Bloque 1) — pantalla propia del panel administrativo, además del tab
 * contextual en Producto (decisión §I, Bloque 2: ver `ProductoRecetaTab`,
 * que reutiliza el mismo `RecipeFormDrawer` de acá contextualizado a un
 * producto fijo).
 *
 * Filtro `product_id`/`incluir_historial` son reales server-side (verificado
 * contra el OpenAPI) — por eso este listado NO usa `usePaginatedResource`
 * (su efecto solo reacciona a page/pageSize/reloadToken, no a filtros
 * adicionales): se compone el mismo patrón a mano, con esos dos filtros en
 * las dependencias del efecto.
 */
export function RecetasPage() {
  const { hasPermission } = useAuth()
  const canManage = hasPermission('recipes.manage')

  const productsResource = useApiResource(() => listProducts({ limit: 200 }), true)
  const products = useMemo(() => productsResource.data?.items ?? [], [productsResource.data])
  const productNameById = useMemo(() => new Map(products.map((p) => [p.id, p.nombre])), [products])

  const [productFilter, setProductFilter] = useState('')
  const [incluirHistorial, setIncluirHistorial] = useState(false)
  const [page, setPage] = useState(1)
  const [reloadToken, setReloadToken] = useState(0)
  const [listState, setListState] = useState<{
    items: RecipeResponse[]
    total: number
    loading: boolean
    error: 'forbidden' | 'failed' | null
  }>({ items: [], total: 0, loading: true, error: null })

  useEffect(() => {
    setPage(1)
  }, [productFilter, incluirHistorial])

  useEffect(() => {
    let cancelled = false
    setListState((prev) => ({ ...prev, loading: true, error: null }))
    const { limit, offset } = toLimitOffset(page, PAGE_SIZE)
    listRecipes({ product_id: productFilter || undefined, incluir_historial: incluirHistorial, limit, offset })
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
  }, [productFilter, incluirHistorial, page, reloadToken])

  const reload = useCallback(() => setReloadToken((token) => token + 1), [])

  const [drawerState, setDrawerState] = useState<DrawerState>(null)

  function handleSaved() {
    setDrawerState(null)
    reload()
  }

  const columns: Column<RecipeResponse>[] = [
    { key: 'producto', header: 'Producto', render: (row) => productNameById.get(row.product_id) ?? '—' },
    { key: 'version', header: 'Versión', render: (row) => `v${row.version}` },
    {
      key: 'rendimiento',
      header: 'Rendimiento',
      render: (row) => `${row.rendimiento_porciones} porción${row.rendimiento_porciones === 1 ? '' : 'es'}`,
    },
    { key: 'ingredientes', header: 'Ingredientes', render: (row) => row.items.length },
    {
      key: 'estado',
      header: 'Estado',
      render: (row) => <RecipeStatusBadge vigente={row.vigente_hasta === null} />,
    },
    { key: 'vigente_desde', header: 'Vigente desde', render: (row) => formatDateTime(row.vigente_desde) },
    {
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => setDrawerState({ mode: 'view', recipe: row })}>
            Ver detalle
          </Button>
          {canManage && row.vigente_hasta === null && (
            <Button type="button" variant="ghost" size="sm" onClick={() => setDrawerState({ mode: 'edit', recipe: row })}>
              Editar
            </Button>
          )}
        </div>
      ),
    },
  ]

  const canCreate = products.length > 0

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recetas"
        description="Receta vigente de cada producto — versionada: editar cierra la versión actual y crea una nueva."
        action={
          <PermissionGuard permission="recipes.manage">
            <Button type="button" onClick={() => setDrawerState({ mode: 'create' })} disabled={!canCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva receta
            </Button>
          </PermissionGuard>
        }
      />

      <div className="flex flex-wrap items-end gap-4">
        <div className="w-64">
          <Select
            label="Filtrar por producto"
            value={productFilter}
            onChange={(event) => setProductFilter(event.target.value)}
            options={[{ value: '', label: 'Todos los productos' }, ...products.map((p) => ({ value: p.id, label: p.nombre }))]}
          />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm text-gray-700">
          <input
            type="checkbox"
            checked={incluirHistorial}
            onChange={(event) => setIncluirHistorial(event.target.checked)}
            className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
          />
          Incluir versiones históricas
        </label>
      </div>

      {listState.loading && listState.items.length === 0 && <LoadingState label="Cargando recetas…" />}

      {!listState.loading && listState.error && (
        <ErrorState
          description="No se pudieron cargar las recetas."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!listState.loading && !listState.error && listState.total === 0 && (
        <EmptyState
          title="Todavía no hay recetas cargadas"
          description={
            canCreate
              ? 'Crea la primera para poder vender un producto con receta.'
              : 'Primero necesitas al menos un producto cargado.'
          }
          action={
            <PermissionGuard permission="recipes.manage">
              <Button type="button" onClick={() => setDrawerState({ mode: 'create' })} disabled={!canCreate}>
                Crear la primera
              </Button>
            </PermissionGuard>
          }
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

      {drawerState && (
        <RecipeFormDrawer
          mode={drawerState.mode}
          recipe={drawerState.mode === 'create' ? null : drawerState.recipe}
          productOptions={[{ value: '', label: 'Selecciona un producto' }, ...products.map((p) => ({ value: p.id, label: p.nombre }))]}
          resolveProductLabel={(productId) => productNameById.get(productId) ?? '—'}
          onClose={() => setDrawerState(null)}
          onSaved={handleSaved}
        />
      )}
    </div>
  )
}
