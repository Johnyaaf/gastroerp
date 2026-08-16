import { useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  createProductVariant,
  deleteProductVariant,
  listKitchenStations,
  listProductVariants,
  updateProductVariant,
} from '@/api/resources'
import type { ProductVariantResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

interface FormState {
  nombre: string
  precio_venta_override: string
  sku: string
  kitchen_station_id: string
}

const EMPTY_FORM: FormState = { nombre: '', precio_venta_override: '', sku: '', kitchen_station_id: '' }

function toFormState(variant: ProductVariantResponse): FormState {
  return {
    nombre: variant.nombre,
    precio_venta_override: variant.precio_venta_override ?? '',
    sku: variant.sku ?? '',
    kitchen_station_id: variant.kitchen_station_id ?? '',
  }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; variant: ProductVariantResponse } | null

/**
 * Tab Variantes (05_FRONTEND_MODULE_01_SPEC.md §2.8): tabla simple con
 * creación/edición en Drawer pequeño (a diferencia de la página completa
 * del producto, la variante sí cabe en un drawer). "Eliminar variante" es
 * DELETE físico real hoy (ver informe) — se le pide confirmación explícita
 * de que es irreversible, más fuerte que el "Desactivar" estándar.
 */
export function ProductoVariantesTab({ productId }: { productId: string }) {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('products.manage')

  const stationsResource = useApiResource(() => listKitchenStations({ limit: 200 }), true)
  const stations = useMemo(() => stationsResource.data?.items ?? [], [stationsResource.data])
  const stationNameById = useMemo(() => new Map(stations.map((s) => [s.id, s.nombre])), [stations])

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) => listProductVariants(productId, params),
    { enabled: true, pageSize: 20 },
  )

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<ProductVariantResponse | null>(null)
  const [deleting, setDeleting] = useState(false)

  function openCreate() {
    setForm(EMPTY_FORM)
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(variant: ProductVariantResponse) {
    setForm(toFormState(variant))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', variant })
  }

  function closeDrawer() {
    if (saving) return
    setDrawerState(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    if (!form.nombre.trim()) {
      setNombreError('El nombre es obligatorio')
      return
    }
    setNombreError(undefined)

    setSaving(true)
    try {
      const payload = {
        nombre: form.nombre.trim(),
        precio_venta_override: form.precio_venta_override.trim() || null,
        sku: form.sku.trim() || null,
        kitchen_station_id: form.kitchen_station_id || null,
      }
      if (drawerState?.mode === 'edit') {
        await updateProductVariant(productId, drawerState.variant.id, payload)
        toast.success('Variante actualizada correctamente.')
      } else {
        await createProductVariant(productId, payload)
        toast.success('Variante creada correctamente.')
      }
      setDrawerState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('nombre')) setNombreError(message)
        else setDrawerError(message)
      } else {
        setDrawerError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await deleteProductVariant(productId, deleteTarget.id)
      toast.success(`Variante "${deleteTarget.nombre}" eliminada.`)
      setDeleteTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo eliminar la variante.'
      toast.error(message)
    } finally {
      setDeleting(false)
    }
  }

  const columns: Column<ProductVariantResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    {
      key: 'precio',
      header: 'Precio override',
      render: (row) => (row.precio_venta_override ? `$${row.precio_venta_override}` : 'Hereda del producto'),
    },
    { key: 'sku', header: 'SKU', render: (row) => row.sku ?? '—' },
    {
      key: 'estacion',
      header: 'Estación override',
      render: (row) => (row.kitchen_station_id ? (stationNameById.get(row.kitchen_station_id) ?? '—') : '—'),
    },
  ]

  if (canManage) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(row)}>
            Editar
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => setDeleteTarget(row)}>
            Eliminar
          </Button>
        </div>
      ),
    })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <PermissionGuard permission="products.manage">
          <Button type="button" onClick={openCreate}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nueva variante
          </Button>
        </PermissionGuard>
      </div>

      {loading && items.length === 0 && <LoadingState label="Cargando variantes…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las variantes."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Este producto todavía no tiene variantes"
          description="Las variantes son opcionales (ej. tamaños Chico/Grande)."
          action={
            <PermissionGuard permission="products.manage">
              <Button type="button" onClick={openCreate}>
                Agregar la primera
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
        title={drawerState?.mode === 'edit' ? 'Editar variante' : 'Nueva variante'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="variante-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="variante-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
            disabled={saving}
            required
          />
          <Input
            label="Precio override"
            type="number"
            value={form.precio_venta_override}
            onChange={(event) => setForm({ ...form, precio_venta_override: event.target.value })}
            hint="Opcional — si se deja vacío, hereda el precio del producto base."
            disabled={saving}
          />
          <Input
            label="SKU"
            value={form.sku}
            onChange={(event) => setForm({ ...form, sku: event.target.value })}
            hint="Opcional."
            disabled={saving}
          />
          <Select
            label="Estación override"
            value={form.kitchen_station_id}
            onChange={(event) => setForm({ ...form, kitchen_station_id: event.target.value })}
            disabled={saving}
            options={[
              { value: '', label: 'Hereda la estación del producto' },
              ...stations.map((s) => ({ value: s.id, label: s.nombre })),
            ]}
          />
          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Eliminar variante"
        description={
          deleteTarget
            ? `¿Confirmas eliminar la variante "${deleteTarget.nombre}"? Esta acción es permanente y no se puede deshacer.`
            : undefined
        }
        confirmLabel="Eliminar"
        tone="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
