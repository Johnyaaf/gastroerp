import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activatePosTerminal,
  createPosTerminal,
  deactivatePosTerminal,
  listLocations,
  listPosTerminals,
  updatePosTerminal,
} from '@/api/resources'
import type { PosTerminalResponse } from '@/api/types'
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
  nombre: string
  proveedor: string
  codigo_comercio: string
  location_id: string
}

const EMPTY_FORM: FormState = { nombre: '', proveedor: '', codigo_comercio: '', location_id: '' }

function toFormState(terminal: PosTerminalResponse): FormState {
  return {
    nombre: terminal.nombre,
    proveedor: terminal.proveedor ?? '',
    codigo_comercio: terminal.codigo_comercio ?? '',
    location_id: terminal.location_id,
  }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; terminal: PosTerminalResponse } | null

/**
 * Pantalla Terminales POS (05_FRONTEND_MODULE_01_SPEC.md §2.10): patrón CRUD
 * estándar 2.0. Requiere seleccionar el local al crear (respeta
 * `LocationContext` como valor por defecto, editable — pedido explícito del
 * prompt). La lista respeta el local activo igual que Estaciones, mismo
 * razonamiento (entidad real `location_id`-scoped, §1).
 */
export function TerminalesPage() {
  const { hasPermission } = useAuth()
  const { selectedLocationId } = useActiveLocation()
  const toast = useToast()
  const canManage = hasPermission('pos_terminals.manage')

  const locationsResource = useApiResource(() => listLocations({ limit: 200 }), true)
  const locations = useMemo(() => locationsResource.data?.items ?? [], [locationsResource.data])
  const locationNameById = useMemo(() => new Map(locations.map((l) => [l.id, l.nombre])), [locations])

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) => listPosTerminals({ ...params, location_id: selectedLocationId ?? undefined }),
    { enabled: true },
  )

  useEffect(() => {
    onPageChange(1)
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedLocationId])

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<PosTerminalResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  function openCreate() {
    setForm({ ...EMPTY_FORM, location_id: selectedLocationId ?? locations[0]?.id ?? '' })
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(terminal: PosTerminalResponse) {
    setForm(toFormState(terminal))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', terminal })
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
      if (drawerState?.mode === 'edit') {
        await updatePosTerminal(drawerState.terminal.id, {
          nombre: form.nombre.trim(),
          proveedor: form.proveedor.trim() || null,
          codigo_comercio: form.codigo_comercio.trim() || null,
        })
        toast.success('Terminal actualizada correctamente.')
      } else {
        if (!form.location_id) {
          setDrawerError('Selecciona un local.')
          setSaving(false)
          return
        }
        await createPosTerminal({
          location_id: form.location_id,
          nombre: form.nombre.trim(),
          proveedor: form.proveedor.trim() || null,
          codigo_comercio: form.codigo_comercio.trim() || null,
        })
        toast.success('Terminal creada correctamente.')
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
      await deactivatePosTerminal(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivada.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar la terminal.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(terminal: PosTerminalResponse) {
    try {
      await activatePosTerminal(terminal.id)
      toast.success(`"${terminal.nombre}" fue activada.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar la terminal.'
      toast.error(message)
    }
  }

  const columns: Column<PosTerminalResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'local', header: 'Local', render: (row) => locationNameById.get(row.location_id) ?? '—' },
    { key: 'proveedor', header: 'Proveedor', render: (row) => row.proveedor ?? '—' },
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
        title="Terminales POS"
        description="Terminales de cobro del local activo."
        action={
          <PermissionGuard permission="pos_terminals.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva terminal
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando terminales…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las terminales."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay terminales configuradas"
          description="Crea la primera para empezar a cobrar."
          action={
            <PermissionGuard permission="pos_terminals.manage">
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
        title={drawerState?.mode === 'edit' ? 'Editar terminal' : 'Nueva terminal'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="terminales-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="terminales-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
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
            label="Proveedor"
            value={form.proveedor}
            onChange={(event) => setForm({ ...form, proveedor: event.target.value })}
            disabled={saving}
          />
          <Input
            label="Código de comercio"
            value={form.codigo_comercio}
            onChange={(event) => setForm({ ...form, codigo_comercio: event.target.value })}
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
        title="Desactivar terminal"
        description={
          confirmTarget ? `¿Confirmas desactivar la terminal "${confirmTarget.nombre}"?` : undefined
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
