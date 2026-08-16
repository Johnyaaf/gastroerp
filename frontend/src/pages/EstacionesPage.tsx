import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import { createKitchenStation, listKitchenStations, listLocations, updateKitchenStation } from '@/api/resources'
import type { KitchenStationResponse } from '@/api/types'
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
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

interface FormState {
  nombre: string
  location_id: string
}

type DrawerState = { mode: 'create' } | { mode: 'edit'; station: KitchenStationResponse } | null

/**
 * Pantalla Estaciones de cocina (05_FRONTEND_MODULE_01_SPEC.md §2.10):
 * patrón CRUD estándar 2.0. Dos desviaciones reales confirmadas contra el
 * backend (documentadas en el código de `application/kitchen_stations`, no
 * son gaps nuevos): (1) no existe endpoint dedicado de activar/desactivar —
 * `activo` se cambia con un PATCH normal; (2) es una entidad `location_id`-
 * scoped real, así que la lista respeta el local activo de `LocationContext`
 * (05_FRONTEND_MODULE_01_SPEC.md §1: "filtra automáticamente las pantallas
 * cuyo recurso es local-scoped").
 */
export function EstacionesPage() {
  const { hasPermission } = useAuth()
  const { selectedLocationId } = useActiveLocation()
  const toast = useToast()
  const canManage = hasPermission('kitchen_stations.manage')

  const locationsResource = useApiResource(() => listLocations({ limit: 200 }), true)
  const locations = useMemo(() => locationsResource.data?.items ?? [], [locationsResource.data])
  const locationNameById = useMemo(() => new Map(locations.map((l) => [l.id, l.nombre])), [locations])

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) => listKitchenStations({ ...params, location_id: selectedLocationId ?? undefined }),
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
  const [form, setForm] = useState<FormState>({ nombre: '', location_id: '' })
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  function openCreate() {
    setForm({ nombre: '', location_id: selectedLocationId ?? locations[0]?.id ?? '' })
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create' })
  }

  function openEdit(station: KitchenStationResponse) {
    setForm({ nombre: station.nombre, location_id: station.location_id })
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', station })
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
        await updateKitchenStation(drawerState.station.id, { nombre: form.nombre.trim() })
        toast.success('Estación actualizada correctamente.')
      } else {
        if (!form.location_id) {
          setDrawerError('Selecciona un local.')
          setSaving(false)
          return
        }
        await createKitchenStation({ location_id: form.location_id, nombre: form.nombre.trim() })
        toast.success('Estación creada correctamente.')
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

  async function handleToggleActivo(station: KitchenStationResponse) {
    setTogglingId(station.id)
    try {
      await updateKitchenStation(station.id, { activo: !station.activo })
      toast.success(`"${station.nombre}" fue ${station.activo ? 'desactivada' : 'activada'}.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo cambiar el estado de la estación.'
      toast.error(message)
    } finally {
      setTogglingId(null)
    }
  }

  const columns: Column<KitchenStationResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'local', header: 'Local', render: (row) => locationNameById.get(row.location_id) ?? '—' },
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
          <Button
            type="button"
            variant="ghost"
            size="sm"
            isLoading={togglingId === row.id}
            onClick={() => handleToggleActivo(row)}
          >
            {row.activo ? 'Desactivar' : 'Activar'}
          </Button>
        </div>
      ),
    })
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Estaciones de cocina"
        description="Puntos de preparación del local activo (cocina, barra, despacho…)."
        action={
          <PermissionGuard permission="kitchen_stations.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva estación
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando estaciones…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar las estaciones."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay estaciones configuradas"
          description="Crea la primera para empezar a operar."
          action={
            <PermissionGuard permission="kitchen_stations.manage">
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
        title={drawerState?.mode === 'edit' ? 'Editar estación' : 'Nueva estación'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="estaciones-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="estaciones-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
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
          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>
    </div>
  )
}
