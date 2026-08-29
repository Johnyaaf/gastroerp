import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateUnitOfMeasure,
  createUnitOfMeasure,
  deactivateUnitOfMeasure,
  listUnitsOfMeasure,
  updateUnitOfMeasure,
} from '@/api/resources'
import type { UnitOfMeasureResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

interface FormState {
  nombre: string
}

const EMPTY_FORM: FormState = { nombre: '' }

function toFormState(unit: UnitOfMeasureResponse): FormState {
  return { nombre: unit.nombre }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; unit: UnitOfMeasureResponse } | null

/**
 * Pantalla Unidades de medida (10_MODULE_04_SPEC.md §E.1, §H; 11_FRONTEND_MODULE_04_SPEC.md
 * §E.1, Bloque 1): patrón CRUD estándar 2.0, sin variaciones — mismo molde
 * que `MediosDePagoPage` (company-scoped, sin selector de local).
 */
export function UnidadesDeMedidaPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('units_of_measure.manage')

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listUnitsOfMeasure,
    { enabled: true },
  )

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<UnitOfMeasureResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  function openCreate() {
    setForm(EMPTY_FORM)
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(unit: UnitOfMeasureResponse) {
    setForm(toFormState(unit))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', unit })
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
      const payload = { nombre: form.nombre.trim() }
      if (drawerState?.mode === 'edit') {
        await updateUnitOfMeasure(drawerState.unit.id, payload)
        toast.success('Unidad de medida actualizada correctamente.')
      } else {
        await createUnitOfMeasure(payload)
        toast.success('Unidad de medida creada correctamente.')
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

  async function handleConfirmDeactivate() {
    if (!confirmTarget) return
    setDeactivating(true)
    try {
      await deactivateUnitOfMeasure(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivada.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar la unidad de medida.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(unit: UnitOfMeasureResponse) {
    try {
      await activateUnitOfMeasure(unit.id)
      toast.success(`"${unit.nombre}" fue activada.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar la unidad de medida.'
      toast.error(message)
    }
  }

  const columns: Column<UnitOfMeasureResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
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

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Unidades de medida"
        description="Unidades usadas para cuantificar ingredientes en las recetas (ej. kg, g, l, un)."
        action={
          <PermissionGuard permission="units_of_measure.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva unidad
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando unidades de medida…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las unidades de medida."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay unidades de medida configuradas"
          description="Crea la primera para poder cargar ingredientes."
          action={
            <PermissionGuard permission="units_of_measure.manage">
              <Button type="button" onClick={openCreate}>
                Crear la primera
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
        title={drawerState?.mode === 'edit' ? 'Editar unidad de medida' : 'Nueva unidad de medida'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="unidades-medida-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form
          id="unidades-medida-drawer-form"
          onSubmit={handleSubmit}
          noValidate
          className="flex flex-col gap-4"
        >
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
            disabled={saving}
            placeholder="kg, g, l, ml, un…"
            required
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
        title="Desactivar unidad de medida"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de estar disponible para nuevos ingredientes/recetas.`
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
