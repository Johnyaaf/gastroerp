import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateSupplier,
  createSupplier,
  deactivateSupplier,
  listSuppliers,
  updateSupplier,
} from '@/api/resources'
import type { SupplierResponse } from '@/api/types'
import { isValidRut } from '@/lib/rut'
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
  rut: string
  condiciones_pago: string
}

const EMPTY_FORM: FormState = { nombre: '', rut: '', condiciones_pago: '' }

function toFormState(supplier: SupplierResponse): FormState {
  return {
    nombre: supplier.nombre,
    rut: supplier.rut,
    condiciones_pago: supplier.condiciones_pago ?? '',
  }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; supplier: SupplierResponse } | null

/**
 * Pantalla Proveedores (12_MODULE_05_SPEC.md v1.2 §D, §H;
 * 13_FRONTEND_MODULE_05_SPEC.md §F.1, Bloque 1): patrón CRUD estándar,
 * company-scoped — mismo patrón que IngredientesPage/UnidadesDeMedidaPage.
 * `rut` reutiliza el mismo validador de dígito verificador módulo 11 ya
 * usado en `EmpresaPage` (`@/lib/rut`), sin reimplementar el algoritmo.
 */
export function ProveedoresPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('suppliers.manage')

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listSuppliers,
    { enabled: true },
  )

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<SupplierResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  function openCreate() {
    setForm(EMPTY_FORM)
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(supplier: SupplierResponse) {
    setForm(toFormState(supplier))
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'edit', supplier })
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
    if (!isValidRut(form.rut)) errors.rut = 'RUT inválido'
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setSaving(true)
    try {
      const payload = {
        nombre: form.nombre.trim(),
        rut: form.rut.trim(),
        condiciones_pago: form.condiciones_pago.trim() || null,
      }
      if (drawerState?.mode === 'edit') {
        await updateSupplier(drawerState.supplier.id, payload)
        toast.success('Proveedor actualizado correctamente.')
      } else {
        await createSupplier(payload)
        toast.success('Proveedor creado correctamente.')
      }
      setDrawerState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        const lower = message.toLowerCase()
        if (lower.includes('nombre')) setFieldErrors((prev) => ({ ...prev, nombre: message }))
        else if (lower.includes('rut')) setFieldErrors((prev) => ({ ...prev, rut: message }))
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
      await deactivateSupplier(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el proveedor.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(supplier: SupplierResponse) {
    try {
      await activateSupplier(supplier.id)
      toast.success(`"${supplier.nombre}" fue activado.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el proveedor.'
      toast.error(message)
    }
  }

  const columns: Column<SupplierResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'rut', header: 'RUT', render: (row) => row.rut },
    {
      key: 'condiciones_pago',
      header: 'Condiciones de pago',
      render: (row) => row.condiciones_pago ?? '—',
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
        title="Proveedores"
        description="Proveedores de tu empresa, usados en órdenes de compra y recepciones."
        action={
          <PermissionGuard permission="suppliers.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo proveedor
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando proveedores…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los proveedores."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay proveedores cargados"
          description="Crea el primero para poder generar órdenes de compra."
          action={
            <PermissionGuard permission="suppliers.manage">
              <Button type="button" onClick={openCreate}>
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
        title={drawerState?.mode === 'edit' ? 'Editar proveedor' : 'Nuevo proveedor'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="proveedores-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form
          id="proveedores-drawer-form"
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
          <Input
            label="RUT"
            value={form.rut}
            onChange={(event) => setForm({ ...form, rut: event.target.value })}
            error={fieldErrors.rut}
            hint={fieldErrors.rut ? undefined : 'Formato: 12.345.678-5'}
            disabled={saving}
            required
          />
          <Input
            label="Condiciones de pago"
            value={form.condiciones_pago}
            onChange={(event) => setForm({ ...form, condiciones_pago: event.target.value })}
            disabled={saving}
            hint="Opcional — ej. «30 días», «contado»."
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
        title="Desactivar proveedor"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de estar disponible para nuevas órdenes de compra.`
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
