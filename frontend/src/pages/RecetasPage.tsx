import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  createRecipe,
  listIngredients,
  listProducts,
  listRecipes,
  listUnitsOfMeasure,
  updateRecipe,
  type RecipeItemPayload,
} from '@/api/resources'
import type { RecipeResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { toLimitOffset } from '@/lib/pagination'
import { formatDateTime } from '@/lib/datetime'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { RecipeStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const PAGE_SIZE = 50

interface RecipeItemRow {
  key: string
  ingredient_id: string
  cantidad: string
  unit_of_measure_id: string
  merma_pct: string
  es_opcional: boolean
  es_descontable: boolean
}

function newRow(): RecipeItemRow {
  return {
    key: crypto.randomUUID(),
    ingredient_id: '',
    cantidad: '',
    unit_of_measure_id: '',
    merma_pct: '0',
    es_opcional: false,
    es_descontable: true,
  }
}

interface FormState {
  product_id: string
  rendimiento_porciones: string
  items: RecipeItemRow[]
}

function emptyForm(): FormState {
  return { product_id: '', rendimiento_porciones: '1', items: [newRow()] }
}

function toFormState(recipe: RecipeResponse): FormState {
  return {
    product_id: recipe.product_id,
    rendimiento_porciones: String(recipe.rendimiento_porciones),
    items: recipe.items.map((item) => ({
      key: item.id,
      ingredient_id: item.ingredient_id,
      cantidad: item.cantidad,
      unit_of_measure_id: item.unit_of_measure_id,
      merma_pct: item.merma_pct,
      es_opcional: item.es_opcional,
      es_descontable: item.es_descontable,
    })),
  }
}

type DrawerState =
  | { mode: 'create' }
  | { mode: 'edit'; recipe: RecipeResponse }
  | { mode: 'view'; recipe: RecipeResponse }
  | null

interface FieldErrors {
  product_id?: string
  rendimiento_porciones?: string
  items?: string
  rows: Record<string, { ingredient_id?: string; cantidad?: string; unit_of_measure_id?: string; merma_pct?: string }>
}

function validate(form: FormState): { errors: FieldErrors; valid: boolean } {
  const errors: FieldErrors = { rows: {} }

  if (!form.product_id) errors.product_id = 'Debe seleccionar un producto'

  const rendimiento = Number(form.rendimiento_porciones)
  if (!form.rendimiento_porciones.trim() || !Number.isInteger(rendimiento) || rendimiento < 1) {
    errors.rendimiento_porciones = 'Debe ser un número entero de al menos 1'
  }

  if (form.items.length === 0) {
    errors.items = 'La receta debe tener al menos un ingrediente'
  }

  for (const row of form.items) {
    const rowErrors: { ingredient_id?: string; cantidad?: string; unit_of_measure_id?: string; merma_pct?: string } = {}
    if (!row.ingredient_id) rowErrors.ingredient_id = 'Debe seleccionar un ingrediente'
    const cantidad = Number(row.cantidad)
    if (!row.cantidad.trim() || !Number.isFinite(cantidad) || cantidad <= 0) {
      rowErrors.cantidad = 'Debe ser mayor a 0'
    }
    if (!row.unit_of_measure_id) rowErrors.unit_of_measure_id = 'Debe seleccionar una unidad'
    const merma = row.merma_pct.trim() === '' ? 0 : Number(row.merma_pct)
    if (!Number.isFinite(merma) || merma < 0 || merma >= 1) {
      rowErrors.merma_pct = 'Debe ser un número entre 0 y 1 (ej. 0.10 = 10%)'
    }
    if (Object.keys(rowErrors).length > 0) errors.rows[row.key] = rowErrors
  }

  const valid =
    !errors.product_id &&
    !errors.rendimiento_porciones &&
    !errors.items &&
    Object.keys(errors.rows).length === 0

  return { errors, valid }
}

function toPayloadItems(items: RecipeItemRow[]): RecipeItemPayload[] {
  return items.map((row) => ({
    ingredient_id: row.ingredient_id,
    cantidad: row.cantidad.trim(),
    unit_of_measure_id: row.unit_of_measure_id,
    merma_pct: row.merma_pct.trim() === '' ? '0' : row.merma_pct.trim(),
    es_opcional: row.es_opcional,
    es_descontable: row.es_descontable,
  }))
}

/**
 * Pantalla Recetas (10_MODULE_04_SPEC.md §E.2, §H; 11_FRONTEND_MODULE_04_SPEC.md
 * §E.2, Bloque 1) — pantalla propia del panel administrativo, además del tab
 * contextual en Producto (decisión §I, Bloque 2, no se construye acá).
 *
 * "Editar" una receta vigente NUNCA edita in-place: `PATCH /recipes/{id}`
 * cierra la versión vigente y crea una nueva (§E) — por eso el submit de
 * `mode: 'edit'` no llama al backend directamente, abre un `ConfirmDialog`
 * con la advertencia explícita primero (11_FRONTEND_MODULE_04_SPEC.md §E.2:
 * "nunca una edición silenciosa").
 *
 * Filtro `product_id`/`incluir_historial` son reales server-side (verificado
 * contra el OpenAPI) — por eso este listado NO usa `usePaginatedResource`
 * (su efecto solo reacciona a page/pageSize/reloadToken, no a filtros
 * adicionales): se compone el mismo patrón a mano, con esos dos filtros en
 * las dependencias del efecto.
 */
export function RecetasPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('recipes.manage')

  const productsResource = useApiResource(() => listProducts({ limit: 200 }), true)
  const products = useMemo(() => productsResource.data?.items ?? [], [productsResource.data])
  const productNameById = useMemo(() => new Map(products.map((p) => [p.id, p.nombre])), [products])

  const ingredientsResource = useApiResource(() => listIngredients({ limit: 200 }), true)
  const ingredients = useMemo(() => ingredientsResource.data?.items ?? [], [ingredientsResource.data])

  const unitsResource = useApiResource(() => listUnitsOfMeasure({ limit: 200 }), true)
  const units = useMemo(() => unitsResource.data?.items ?? [], [unitsResource.data])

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
  const [form, setForm] = useState<FormState>(emptyForm())
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({ rows: {} })
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmNewVersion, setConfirmNewVersion] = useState(false)

  function openCreate() {
    setForm(emptyForm())
    setFieldErrors({ rows: {} })
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(recipe: RecipeResponse) {
    setForm(toFormState(recipe))
    setFieldErrors({ rows: {} })
    setDrawerError(null)
    setDrawerState({ mode: 'edit', recipe })
  }

  function openView(recipe: RecipeResponse) {
    setForm(toFormState(recipe))
    setFieldErrors({ rows: {} })
    setDrawerError(null)
    setDrawerState({ mode: 'view', recipe })
  }

  function closeDrawer() {
    if (saving) return
    setDrawerState(null)
    setConfirmNewVersion(false)
  }

  function addRow() {
    setForm((prev) => ({ ...prev, items: [...prev.items, newRow()] }))
  }

  function removeRow(key: string) {
    setForm((prev) => ({ ...prev, items: prev.items.filter((row) => row.key !== key) }))
  }

  function updateRow(key: string, patch: Partial<RecipeItemRow>) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    }))
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    const { errors, valid } = validate(form)
    setFieldErrors(errors)
    if (!valid) return

    if (drawerState?.mode === 'edit') {
      setConfirmNewVersion(true)
      return
    }
    void doCreate()
  }

  async function doCreate() {
    setSaving(true)
    try {
      await createRecipe({
        product_id: form.product_id,
        rendimiento_porciones: Number(form.rendimiento_porciones),
        items: toPayloadItems(form.items),
      })
      toast.success('Receta creada correctamente.')
      setDrawerState(null)
      reload()
    } catch (err) {
      setDrawerError(err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.')
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmNewVersion() {
    if (drawerState?.mode !== 'edit') return
    setSaving(true)
    try {
      await updateRecipe(drawerState.recipe.id, {
        rendimiento_porciones: Number(form.rendimiento_porciones),
        items: toPayloadItems(form.items),
      })
      toast.success('Se creó una nueva versión de la receta. La anterior quedó archivada.')
      setConfirmNewVersion(false)
      setDrawerState(null)
      reload()
    } catch (err) {
      setConfirmNewVersion(false)
      setDrawerError(err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.')
    } finally {
      setSaving(false)
    }
  }

  const readOnly = drawerState?.mode === 'view'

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
          <Button type="button" variant="ghost" size="sm" onClick={() => openView(row)}>
            Ver detalle
          </Button>
          {canManage && row.vigente_hasta === null && (
            <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(row)}>
              Editar
            </Button>
          )}
        </div>
      ),
    },
  ]

  const productOptions = [
    { value: '', label: 'Selecciona un producto' },
    ...products.map((p) => ({ value: p.id, label: p.nombre })),
  ]
  const ingredientOptions = [
    { value: '', label: 'Selecciona un ingrediente' },
    ...ingredients.map((i) => ({ value: i.id, label: i.nombre })),
  ]
  const unitOptions = [
    { value: '', label: 'Selecciona una unidad' },
    ...units.map((u) => ({ value: u.id, label: u.nombre })),
  ]

  const canCreate = products.length > 0 && ingredients.length > 0 && units.length > 0

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recetas"
        description="Receta vigente de cada producto — versionada: editar cierra la versión actual y crea una nueva."
        action={
          <PermissionGuard permission="recipes.manage">
            <Button type="button" onClick={openCreate} disabled={!canCreate}>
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
              : 'Primero necesitas al menos un producto, un ingrediente y una unidad de medida.'
          }
          action={
            <PermissionGuard permission="recipes.manage">
              <Button type="button" onClick={openCreate} disabled={!canCreate}>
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

      <Drawer
        open={drawerState !== null}
        onClose={closeDrawer}
        title={
          drawerState?.mode === 'edit'
            ? 'Editar receta (crea una nueva versión)'
            : drawerState?.mode === 'view'
              ? 'Receta (versión histórica, solo lectura)'
              : 'Nueva receta'
        }
        footer={
          readOnly ? (
            <Button type="button" variant="secondary" onClick={closeDrawer}>
              Cerrar detalle
            </Button>
          ) : (
            <>
              <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
                Cancelar
              </Button>
              <Button type="submit" form="recetas-drawer-form" isLoading={saving}>
                Guardar
              </Button>
            </>
          )
        }
      >
        <form id="recetas-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Select
            label="Producto"
            value={form.product_id}
            onChange={(event) => setForm({ ...form, product_id: event.target.value })}
            error={fieldErrors.product_id}
            disabled={saving || drawerState?.mode !== 'create'}
            options={
              drawerState && drawerState.mode !== 'create'
                ? [{ value: form.product_id, label: productNameById.get(form.product_id) ?? '—' }]
                : productOptions
            }
          />
          <Input
            label="Rendimiento (porciones)"
            type="number"
            min={1}
            step={1}
            value={form.rendimiento_porciones}
            onChange={(event) => setForm({ ...form, rendimiento_porciones: event.target.value })}
            error={fieldErrors.rendimiento_porciones}
            disabled={saving || readOnly}
            required
          />

          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">Ingredientes de la receta</span>
              {!readOnly && (
                <Button type="button" variant="secondary" size="sm" onClick={addRow}>
                  Agregar ingrediente
                </Button>
              )}
            </div>
            {fieldErrors.items && (
              <p role="alert" className="text-sm text-red-600">
                {fieldErrors.items}
              </p>
            )}
            {form.items.map((row, index) => {
              const rowErrors = fieldErrors.rows[row.key] ?? {}
              return (
                <div key={row.key} className="flex flex-col gap-2 rounded-md border border-gray-200 p-3">
                  <Select
                    label={`Ingrediente ${index + 1}`}
                    value={row.ingredient_id}
                    onChange={(event) => updateRow(row.key, { ingredient_id: event.target.value })}
                    error={rowErrors.ingredient_id}
                    disabled={saving || readOnly}
                    options={ingredientOptions}
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      label="Cantidad"
                      type="number"
                      step="0.0001"
                      min={0}
                      value={row.cantidad}
                      onChange={(event) => updateRow(row.key, { cantidad: event.target.value })}
                      error={rowErrors.cantidad}
                      disabled={saving || readOnly}
                    />
                    <Select
                      label="Unidad"
                      value={row.unit_of_measure_id}
                      onChange={(event) => updateRow(row.key, { unit_of_measure_id: event.target.value })}
                      error={rowErrors.unit_of_measure_id}
                      disabled={saving || readOnly}
                      options={unitOptions}
                    />
                  </div>
                  <Input
                    label="Merma (%)"
                    type="number"
                    step="0.01"
                    min={0}
                    max={0.99}
                    value={row.merma_pct}
                    onChange={(event) => updateRow(row.key, { merma_pct: event.target.value })}
                    error={rowErrors.merma_pct}
                    hint="Fracción entre 0 y 1 (ej. 0.10 = 10% de merma)"
                    disabled={saving || readOnly}
                  />
                  <div className="flex flex-wrap gap-4">
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={row.es_opcional}
                        onChange={(event) => updateRow(row.key, { es_opcional: event.target.checked })}
                        disabled={saving || readOnly}
                        className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                      />
                      Opcional
                    </label>
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={row.es_descontable}
                        onChange={(event) => updateRow(row.key, { es_descontable: event.target.checked })}
                        disabled={saving || readOnly}
                        className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                      />
                      Descuenta stock
                    </label>
                  </div>
                  {!readOnly && form.items.length > 1 && (
                    <div className="flex justify-end">
                      <Button type="button" variant="ghost" size="sm" onClick={() => removeRow(row.key)}>
                        Quitar
                      </Button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>

      <ConfirmDialog
        open={confirmNewVersion}
        title="Crear nueva versión de la receta"
        description="Esto creará una nueva versión de la receta; la versión anterior queda archivada, no se pierde."
        confirmLabel="Crear nueva versión"
        tone="primary"
        isLoading={saving}
        onConfirm={handleConfirmNewVersion}
        onCancel={() => setConfirmNewVersion(false)}
      />
    </div>
  )
}
