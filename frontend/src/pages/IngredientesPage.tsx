import { useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateIngredient,
  createIngredient,
  deactivateIngredient,
  listIngredientStocks,
  listIngredients,
  listUnitsOfMeasure,
  updateIngredient,
} from '@/api/resources'
import type { IngredientResponse, IngredientStockResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

interface FormState {
  nombre: string
  unit_of_measure_id: string
}

const EMPTY_FORM: FormState = { nombre: '', unit_of_measure_id: '' }

function toFormState(ingredient: IngredientResponse): FormState {
  return { nombre: ingredient.nombre, unit_of_measure_id: ingredient.unit_of_measure_id }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; ingredient: IngredientResponse } | null

/**
 * Pantalla Ingredientes (10_MODULE_04_SPEC.md §E.1, §H; 11_FRONTEND_MODULE_04_SPEC.md
 * §E.1, Bloque 1): patrón CRUD estándar 2.0. Company-scoped desde la
 * corrección del backend (v1.3) — sin selector de local en el formulario,
 * a diferencia de Estaciones/Terminales.
 */
export function IngredientesPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('ingredients.manage')
  const canViewStock = hasPermission('inventory.view')
  const { locations } = useActiveLocation()
  const locationNameById = useMemo(() => {
    const map = new Map<string, string>()
    for (const location of locations) map.set(location.id, location.nombre)
    return map
  }, [locations])

  const unitsResource = useApiResource(() => listUnitsOfMeasure({ limit: 200 }), true)
  const units = useMemo(() => unitsResource.data?.items ?? [], [unitsResource.data])
  const unitNameById = useMemo(() => {
    const map = new Map<string, string>()
    for (const unit of units) map.set(unit.id, unit.nombre)
    return map
  }, [units])

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listIngredients,
    { enabled: true },
  )

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<IngredientResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  const [stockTarget, setStockTarget] = useState<IngredientResponse | null>(null)
  const stockResource = useApiResource(
    () => listIngredientStocks(stockTarget!.id, { limit: 200 }),
    stockTarget !== null,
    [stockTarget?.id],
  )

  function openCreate() {
    setForm(EMPTY_FORM)
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(ingredient: IngredientResponse) {
    setForm(toFormState(ingredient))
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'edit', ingredient })
  }

  function closeDrawer() {
    if (saving) return
    setDrawerState(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    const errors: Record<string, string> = {}
    if (!form.nombre.trim()) errors.nombre = 'El nombre es obligatorio'
    if (!form.unit_of_measure_id) errors.unit_of_measure_id = 'Debe seleccionar una unidad de medida'
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setSaving(true)
    try {
      const payload = { nombre: form.nombre.trim(), unit_of_measure_id: form.unit_of_measure_id }
      if (drawerState?.mode === 'edit') {
        await updateIngredient(drawerState.ingredient.id, payload)
        toast.success('Ingrediente actualizado correctamente.')
      } else {
        await createIngredient(payload)
        toast.success('Ingrediente creado correctamente.')
      }
      setDrawerState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        const lower = message.toLowerCase()
        if (lower.includes('nombre')) setFieldErrors((prev) => ({ ...prev, nombre: message }))
        else if (lower.includes('unidad')) setFieldErrors((prev) => ({ ...prev, unit_of_measure_id: message }))
        else setDrawerError(message)
      } else {
        setDrawerError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmDeactivate() {
    if (!confirmTarget) return
    setDeactivating(true)
    try {
      await deactivateIngredient(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el ingrediente.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(ingredient: IngredientResponse) {
    try {
      await activateIngredient(ingredient.id)
      toast.success(`"${ingredient.nombre}" fue activado.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el ingrediente.'
      toast.error(message)
    }
  }

  const columns: Column<IngredientResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    {
      key: 'unidad',
      header: 'Unidad de medida',
      render: (row) => unitNameById.get(row.unit_of_measure_id) ?? '—',
    },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
  ]

  if (canManage || canViewStock) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end gap-2">
          {canViewStock && (
            <Button type="button" variant="ghost" size="sm" onClick={() => setStockTarget(row)}>
              Ver stock
            </Button>
          )}
          {canManage && (
            <>
              <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(row)}>
                Editar
              </Button>
              {row.activo ? (
                <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmTarget(row)}>
                  Desactivar
                </Button>
              ) : (
                <Button type="button" variant="ghost" size="sm" onClick={() => handleActivate(row)}>
                  Activar
                </Button>
              )}
            </>
          )}
        </div>
      ),
    })
  }

  const unitOptions = [
    { value: '', label: 'Selecciona una unidad de medida' },
    ...units.map((unit) => ({ value: unit.id, label: unit.nombre })),
  ]

  const stockColumns: Column<IngredientStockResponse>[] = [
    { key: 'local', header: 'Local', render: (row) => locationNameById.get(row.location_id) ?? '—' },
    {
      key: 'stock_actual',
      header: 'Stock actual',
      render: (row) => {
        const value = Number(row.stock_actual)
        const isNegative = value < 0
        return (
          <span className={isNegative ? 'flex items-center gap-2 font-semibold text-danger-700' : undefined}>
            {row.stock_actual}
            {isNegative && <Badge tone="danger">Negativo</Badge>}
          </span>
        )
      },
    },
    { key: 'costo_promedio', header: 'Costo promedio ponderado', render: (row) => row.costo_promedio_ponderado },
    { key: 'stock_minimo', header: 'Stock mínimo', render: (row) => row.stock_minimo },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Ingredientes"
        description="Insumos usados en las recetas de tus productos, compartidos por toda la empresa."
        action={
          <PermissionGuard permission="ingredients.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo ingrediente
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando ingredientes…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los ingredientes."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay ingredientes cargados"
          description={
            units.length === 0
              ? 'Primero crea al menos una unidad de medida.'
              : 'Crea el primero para poder armar recetas.'
          }
          action={
            <PermissionGuard permission="ingredients.manage">
              <Button type="button" onClick={openCreate} disabled={units.length === 0}>
                Crear el primero
              </Button>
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

      <Drawer
        open={drawerState !== null}
        onClose={closeDrawer}
        title={drawerState?.mode === 'edit' ? 'Editar ingrediente' : 'Nuevo ingrediente'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="ingredientes-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form
          id="ingredientes-drawer-form"
          onSubmit={handleSubmit}
          noValidate
          className="flex flex-col gap-4"
        >
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={fieldErrors.nombre}
            disabled={saving}
            required
          />
          <Select
            label="Unidad de medida"
            value={form.unit_of_measure_id}
            onChange={(event) => setForm({ ...form, unit_of_measure_id: event.target.value })}
            error={fieldErrors.unit_of_measure_id}
            disabled={saving}
            options={unitOptions}
          />
          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>

      <ConfirmDialog
        open={confirmTarget !== null}
        title="Desactivar ingrediente"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de estar disponible para nuevas recetas.`
            : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmTarget(null)}
      />

      <Drawer
        open={stockTarget !== null}
        onClose={() => setStockTarget(null)}
        title={stockTarget ? `Stock — ${stockTarget.nombre}` : 'Stock'}
      >
        <div className="flex flex-col gap-4">
          {stockResource.loading && <LoadingState label="Cargando stock…" />}
          {stockResource.error && <ErrorState description="No se pudo cargar el stock del ingrediente." />}
          {!stockResource.loading && !stockResource.error && (
            <DataTable
              columns={stockColumns}
              rows={stockResource.data?.items ?? []}
              getRowKey={(row) => row.id}
              emptyMessage="Este ingrediente todavía no tiene stock registrado en ningún local."
            />
          )}
        </div>
      </Drawer>
    </div>
  )
}
