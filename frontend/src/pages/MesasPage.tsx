import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import { activateTable, createTable, deactivateTable, listLocations, listTables, updateTable } from '@/api/resources'
import type { TableResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useApiResource } from '@/hooks/useApiResource'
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

interface FormState {
  numero: string
  nombre: string
  zona: string
  capacidad: string
  posicion_x: string
  posicion_y: string
  location_id: string
}

const EMPTY_FORM: FormState = {
  numero: '',
  nombre: '',
  zona: '',
  capacidad: '',
  posicion_x: '',
  posicion_y: '',
  location_id: '',
}

function toFormState(table: TableResponse): FormState {
  return {
    numero: String(table.numero),
    nombre: table.nombre ?? '',
    zona: table.zona ?? '',
    capacidad: String(table.capacidad),
    posicion_x: table.posicion_x ?? '',
    posicion_y: table.posicion_y ?? '',
    location_id: table.location_id,
  }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; table: TableResponse } | null

/**
 * Pantalla Mesas (05_FRONTEND_MODULE_01_SPEC.md §2.11): MVP de lista/tabla,
 * sin editor visual de plano — el drag-and-drop de posición X/Y queda
 * diferido explícitamente al módulo POS (sección 14.B), no se construye ni
 * parcialmente aquí; posición X/Y son campos numéricos simples en el
 * formulario, nada más. Patrón CRUD estándar 2.0, `location_id`-scoped
 * igual que Estaciones/Terminales del Bloque 3 (respeta `LocationContext`).
 *
 * `estado` (libre/ocupada/reservada/en_pago) es información operativa de
 * solo lectura — la controla el módulo POS, no esta pantalla; toda mesa
 * nueva nace "libre" y no hay forma de cambiarlo desde acá. Es un campo
 * distinto de `activo` (catálogo, con Desactivar/Activar del patrón
 * estándar) — se muestran como dos columnas separadas para no confundirlos.
 */
export function MesasPage() {
  const { hasPermission } = useAuth()
  const { selectedLocationId } = useActiveLocation()
  const toast = useToast()
  const canManage = hasPermission('tables.manage')

  const locationsResource = useApiResource(() => listLocations({ limit: 200 }), true)
  const locations = useMemo(() => locationsResource.data?.items ?? [], [locationsResource.data])

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) => listTables({ ...params, location_id: selectedLocationId ?? undefined }),
    { enabled: true },
  )

  // El fetcher no está en las deps del efecto interno de usePaginatedResource
  // (a propósito, mismo patrón que useApiResource) — cambiar el local activo
  // debe forzar un refetch explícito.
  useEffect(() => {
    onPageChange(1)
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedLocationId])

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [fieldErrors, setFieldErrors] = useState<{ numero?: string; capacidad?: string }>({})
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<TableResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  function openCreate() {
    setForm({ ...EMPTY_FORM, location_id: selectedLocationId ?? locations[0]?.id ?? '' })
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(table: TableResponse) {
    setForm(toFormState(table))
    setFieldErrors({})
    setDrawerError(null)
    setDrawerState({ mode: 'edit', table })
  }

  function closeDrawer() {
    if (saving) return
    setDrawerState(null)
  }

  function parseOptionalNumber(value: string): number | null | undefined {
    if (!value.trim()) return null
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : undefined
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    const errors: { numero?: string; capacidad?: string } = {}
    const numero = Number(form.numero)
    const capacidad = Number(form.capacidad)
    if (!form.numero.trim() || !Number.isFinite(numero)) errors.numero = 'El número es obligatorio'
    if (!form.capacidad.trim() || !Number.isFinite(capacidad) || capacidad <= 0) {
      errors.capacidad = 'La capacidad debe ser mayor a 0'
    }
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setSaving(true)
    try {
      const shared = {
        numero,
        capacidad,
        nombre: form.nombre.trim() || null,
        zona: form.zona.trim() || null,
        posicion_x: parseOptionalNumber(form.posicion_x) ?? null,
        posicion_y: parseOptionalNumber(form.posicion_y) ?? null,
      }
      if (drawerState?.mode === 'edit') {
        await updateTable(drawerState.table.id, shared)
        toast.success('Mesa actualizada correctamente.')
      } else {
        if (!form.location_id) {
          setDrawerError('Selecciona un local.')
          setSaving(false)
          return
        }
        await createTable({ ...shared, location_id: form.location_id })
        toast.success('Mesa creada correctamente.')
      }
      setDrawerState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('número')) setFieldErrors((prev) => ({ ...prev, numero: message }))
        else if (message.toLowerCase().includes('capacidad')) {
          setFieldErrors((prev) => ({ ...prev, capacidad: message }))
        } else {
          setDrawerError(message)
        }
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
      await deactivateTable(confirmTarget.id)
      toast.success(`Mesa ${confirmTarget.numero} fue desactivada.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar la mesa.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(table: TableResponse) {
    try {
      await activateTable(table.id)
      toast.success(`Mesa ${table.numero} fue activada.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar la mesa.'
      toast.error(message)
    }
  }

  const columns: Column<TableResponse>[] = [
    { key: 'numero', header: 'Número', render: (row) => String(row.numero) },
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre ?? '—' },
    { key: 'zona', header: 'Zona', render: (row) => row.zona ?? '—' },
    { key: 'capacidad', header: 'Capacidad', render: (row) => String(row.capacidad) },
    {
      key: 'estado',
      header: 'Estado operativo',
      render: (row) => <span className="capitalize">{row.estado}</span>,
    },
    { key: 'activo', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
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
        title="Mesas"
        description="Mesas del local activo. El estado operativo (libre/ocupada) lo controla el módulo POS."
        action={
          <PermissionGuard permission="tables.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva mesa
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando mesas…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las mesas."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay mesas configuradas"
          description="Crea la primera para empezar a operar. Un local también puede operar sin mesas (mostrador, delivery, retiro)."
          action={
            <PermissionGuard permission="tables.manage">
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
        title={drawerState?.mode === 'edit' ? 'Editar mesa' : 'Nueva mesa'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="mesas-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="mesas-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Número"
            type="number"
            value={form.numero}
            onChange={(event) => setForm({ ...form, numero: event.target.value })}
            error={fieldErrors.numero}
            disabled={saving}
            required
          />
          {drawerState?.mode === 'create' && (
            <Select
              label="Local"
              value={form.location_id}
              onChange={(event) => setForm({ ...form, location_id: event.target.value })}
              disabled={saving}
              options={locations.map((l) => ({ value: l.id, label: l.nombre }))}
            />
          )}
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            disabled={saving}
          />
          <Input
            label="Zona"
            value={form.zona}
            onChange={(event) => setForm({ ...form, zona: event.target.value })}
            disabled={saving}
          />
          <Input
            label="Capacidad"
            type="number"
            value={form.capacidad}
            onChange={(event) => setForm({ ...form, capacidad: event.target.value })}
            error={fieldErrors.capacidad}
            disabled={saving}
            required
          />
          <Input
            label="Posición X"
            type="number"
            value={form.posicion_x}
            onChange={(event) => setForm({ ...form, posicion_x: event.target.value })}
            hint="Opcional — coordenada para el futuro plano visual."
            disabled={saving}
          />
          <Input
            label="Posición Y"
            type="number"
            value={form.posicion_y}
            onChange={(event) => setForm({ ...form, posicion_y: event.target.value })}
            hint="Opcional — coordenada para el futuro plano visual."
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
        title="Desactivar mesa"
        description={confirmTarget ? `¿Confirmas desactivar la mesa ${confirmTarget.numero}?` : undefined}
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  )
}
