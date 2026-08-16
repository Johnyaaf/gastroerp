import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activatePaymentMethod,
  createPaymentMethod,
  deactivatePaymentMethod,
  listPaymentMethods,
  updatePaymentMethod,
} from '@/api/resources'
import type { PaymentMethodResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const TIPO_OPTIONS = [
  { value: 'efectivo', label: 'Efectivo' },
  { value: 'tarjeta', label: 'Tarjeta' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'otro', label: 'Otro' },
]

interface FormState {
  nombre: string
  tipo: string
}

const EMPTY_FORM: FormState = { nombre: '', tipo: 'efectivo' }

function toFormState(pm: PaymentMethodResponse): FormState {
  return { nombre: pm.nombre, tipo: pm.tipo }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; pm: PaymentMethodResponse } | null

/**
 * Pantalla Medios de pago (05_FRONTEND_MODULE_01_SPEC.md §2.10): patrón CRUD
 * estándar 2.0, sin variaciones. `payment_methods` es company-scoped (no
 * lleva `location_id`), por eso no aplica el filtro de LocationContext que sí
 * usan Estaciones y Terminales.
 */
export function MediosDePagoPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('payment_methods.manage')

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listPaymentMethods,
    { enabled: true },
  )

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<PaymentMethodResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  // Mismo razonamiento que en Locales: solo se puede afirmar con certeza si
  // es "el único medio de pago activo" cuando la página actual contiene el
  // total (total <= pageSize) — con más de una página no se bloquea
  // preventivamente, el backend queda como autoridad.
  const activeCount = total <= pageSize ? items.filter((pm) => pm.activo).length : null

  function openCreate() {
    setForm(EMPTY_FORM)
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(pm: PaymentMethodResponse) {
    setForm(toFormState(pm))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', pm })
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
      const payload = { nombre: form.nombre.trim(), tipo: form.tipo }
      if (drawerState?.mode === 'edit') {
        await updatePaymentMethod(drawerState.pm.id, payload)
        toast.success('Medio de pago actualizado correctamente.')
      } else {
        await createPaymentMethod(payload)
        toast.success('Medio de pago creado correctamente.')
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
      await deactivatePaymentMethod(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el medio de pago.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(pm: PaymentMethodResponse) {
    try {
      await activatePaymentMethod(pm.id)
      toast.success(`"${pm.nombre}" fue activado.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el medio de pago.'
      toast.error(message)
    }
  }

  const columns: Column<PaymentMethodResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    {
      key: 'tipo',
      header: 'Tipo',
      render: (row) => TIPO_OPTIONS.find((t) => t.value === row.tipo)?.label ?? row.tipo,
    },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
  ]

  if (canManage) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => {
        const isOnlyActive = row.activo && activeCount !== null && activeCount <= 1
        return (
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(row)}>
              Editar
            </Button>
            {row.activo ? (
              <span title={isOnlyActive ? 'No puedes desactivar el único medio de pago activo.' : undefined}>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={isOnlyActive}
                  onClick={() => setConfirmTarget(row)}
                >
                  Desactivar
                </Button>
              </span>
            ) : (
              <Button type="button" variant="ghost" size="sm" onClick={() => handleActivate(row)}>
                Activar
              </Button>
            )}
          </div>
        )
      },
    })
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Medios de pago"
        description="Formas de cobro habilitadas para tu empresa."
        action={
          <PermissionGuard permission="payment_methods.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo medio de pago
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando medios de pago…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los medios de pago."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay medios de pago configurados"
          description="Crea el primero para empezar a operar."
          action={
            <PermissionGuard permission="payment_methods.manage">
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
        title={drawerState?.mode === 'edit' ? 'Editar medio de pago' : 'Nuevo medio de pago'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="medios-pago-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form
          id="medios-pago-drawer-form"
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
            required
          />
          <Select
            label="Tipo"
            value={form.tipo}
            onChange={(event) => setForm({ ...form, tipo: event.target.value })}
            options={TIPO_OPTIONS}
            disabled={saving}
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
        title="Desactivar medio de pago"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de estar disponible para cobrar.`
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
