import { useEffect, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateLocation,
  createLocation,
  deactivateLocation,
  listLocations,
  updateLocation,
} from '@/api/resources'
import type { LocationResponse } from '@/api/types'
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

type EstadoFilter = 'all' | 'true' | 'false'

interface LocationFormState {
  nombre: string
  direccion: string
  moneda: string
  zona_horaria: string
}

const EMPTY_FORM: LocationFormState = {
  nombre: '',
  direccion: '',
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
}

function toFormState(location: LocationResponse): LocationFormState {
  return {
    nombre: location.nombre,
    direccion: location.direccion ?? '',
    moneda: location.moneda,
    zona_horaria: location.zona_horaria,
  }
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; location: LocationResponse } | null

/**
 * Pantalla Locales (05_FRONTEND_MODULE_01_SPEC.md §2.4): variación del
 * patrón CRUD estándar 2.0 (DataTable paginado + Drawer). No incluye un
 * buscador de texto porque `GET /locations` no acepta ningún filtro de
 * texto — agregar uno solo filtraría la página cargada, no el catálogo
 * completo, y sería engañoso. El filtro por estado sí es real (04_MODULE_01_SPEC.md
 * §D.3: "Filtros: por estado"): lo resuelve el backend vía `?activo=`, no el
 * cliente.
 */
export function LocalesPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('locations.manage')

  const [estadoFilter, setEstadoFilter] = useState<EstadoFilter>('all')

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) => listLocations({ ...params, activo: estadoFilter === 'all' ? undefined : estadoFilter === 'true' }),
    { enabled: true },
  )

  // El fetcher no está en las deps del efecto interno de usePaginatedResource
  // (a propósito, mismo patrón que useApiResource) — cambiar el filtro debe
  // forzar un refetch explícito con la versión más reciente del fetcher.
  useEffect(() => {
    onPageChange(1)
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [estadoFilter])

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<LocationFormState>(EMPTY_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmTarget, setConfirmTarget] = useState<LocationResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  // Solo se puede afirmar con certeza si un local es "el único activo de la
  // empresa" cuando la página actual contiene TODOS los locales (total <=
  // pageSize) — con más de una página, no hay forma de saberlo sin pedirle
  // al backend un conteo de activos que hoy no expone. En ese caso (raro
  // para este MVP: una cadena con más de 50 locales) no se bloquea el botón
  // preventivamente y se deja que el backend sea la autoridad, igual que en
  // el patrón ya aceptado para Categorías (§2.7).
  const activeCount = total <= pageSize ? items.filter((location) => location.activo).length : null

  function openCreate() {
    setForm(EMPTY_FORM)
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(location: LocationResponse) {
    setForm(toFormState(location))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', location })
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
        direccion: form.direccion.trim() || null,
        moneda: form.moneda.trim() || undefined,
        zona_horaria: form.zona_horaria.trim() || undefined,
      }
      if (drawerState?.mode === 'edit') {
        await updateLocation(drawerState.location.id, payload)
        toast.success('Local actualizado correctamente.')
      } else {
        await createLocation(payload)
        toast.success('Local creado correctamente.')
      }
      setDrawerState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('nombre')) {
          setNombreError(message)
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
      await deactivateLocation(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el local.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(location: LocationResponse) {
    try {
      await activateLocation(location.id)
      toast.success(`"${location.nombre}" fue activado.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el local.'
      toast.error(message)
    }
  }

  const columns: Column<LocationResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'direccion', header: 'Dirección', render: (row) => row.direccion ?? '—' },
    { key: 'moneda', header: 'Moneda', render: (row) => row.moneda },
    { key: 'zona_horaria', header: 'Zona horaria', render: (row) => row.zona_horaria },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
  ]

  if (canManage) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      render: (row) => {
        const isOnlyActive = row.activo && activeCount !== null && activeCount <= 1
        return (
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(row)}>
              Editar
            </Button>
            {row.activo ? (
              <span title={isOnlyActive ? 'No puedes desactivar el único local activo de la empresa.' : undefined}>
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
      className: 'text-right',
    })
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Locales"
        description="Sucursales o puntos de atención de la empresa."
        action={
          <PermissionGuard permission="locations.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo local
            </Button>
          </PermissionGuard>
        }
      />

      <div className="max-w-xs">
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

      {loading && items.length === 0 && <LoadingState label="Cargando locales…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los locales."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title={
            estadoFilter === 'all'
              ? 'Todavía no hay locales configurados'
              : 'Ningún local coincide con el filtro de estado'
          }
          description={estadoFilter === 'all' ? 'Crea el primer local para empezar a operar.' : undefined}
          action={
            estadoFilter === 'all' ? (
              <PermissionGuard permission="locations.manage">
                <Button type="button" onClick={openCreate}>
                  Crear el primero
                </Button>
              </PermissionGuard>
            ) : undefined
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
        title={drawerState?.mode === 'edit' ? 'Editar local' : 'Nuevo local'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="locales-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="locales-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
            disabled={saving}
            required
          />
          <Input
            label="Dirección"
            value={form.direccion}
            onChange={(event) => setForm({ ...form, direccion: event.target.value })}
            disabled={saving}
          />
          <Input
            label="Moneda"
            value={form.moneda}
            onChange={(event) => setForm({ ...form, moneda: event.target.value.toUpperCase() })}
            hint="Código ISO de 3 letras (ej. CLP)."
            maxLength={3}
            disabled={saving}
          />
          <Input
            label="Zona horaria"
            value={form.zona_horaria}
            onChange={(event) => setForm({ ...form, zona_horaria: event.target.value })}
            hint="Formato IANA (ej. America/Santiago)."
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
        title="Desactivar local"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de estar disponible para operar.`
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
