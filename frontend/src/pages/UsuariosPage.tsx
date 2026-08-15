import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateUser,
  deactivateUser,
  listLocations,
  listRoles,
  listUsers,
  resetUserPassword,
} from '@/api/resources'
import type { UserResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { totalPages as computeTotalPages } from '@/lib/pagination'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const PAGE_SIZE = 50
// GET /users no acepta filtro alguno más allá de limit/offset — se pide el
// máximo real que admite el backend (pagination.py::MAX_LIMIT) en una sola
// página y se filtra/pagina en el cliente, para que "filtrar por rol" no
// termine filtrando solo lo que ya estaba cargado en la página actual.
const FETCH_ALL_LIMIT = 200

interface Filters {
  roleId: string
  activo: 'all' | 'true' | 'false'
  locationId: string
}

const EMPTY_FILTERS: Filters = { roleId: '', activo: 'all', locationId: '' }

/**
 * Pantalla Usuarios (05_FRONTEND_MODULE_01_SPEC.md §2.5): DataTable con
 * filtros por rol/estado/local, formulario en página completa aparte
 * (UsuarioFormPage, /usuarios/nuevo y /usuarios/:userId/editar — no en
 * Drawer, por la cantidad de campos relacionados).
 */
export function UsuariosPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('users.edit')

  const usersResource = useApiResource(() => listUsers({ limit: FETCH_ALL_LIMIT, offset: 0 }), true)
  const rolesResource = useApiResource(() => listRoles({ limit: 50 }), true)
  const locationsResource = useApiResource(() => listLocations({ limit: FETCH_ALL_LIMIT }), true)

  const roles = useMemo(() => rolesResource.data?.items ?? [], [rolesResource.data])
  const locations = locationsResource.data?.items ?? []
  const roleNameById = useMemo(() => new Map(roles.map((r) => [r.id, r.nombre])), [roles])

  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  useEffect(() => {
    setPage(1)
  }, [filters])

  const allUsers = useMemo(() => usersResource.data?.items ?? [], [usersResource.data])
  const filteredUsers = useMemo(
    () =>
      allUsers.filter(
        (u) =>
          (!filters.roleId || u.role_id === filters.roleId) &&
          (filters.activo === 'all' || u.activo === (filters.activo === 'true')) &&
          (!filters.locationId || u.location_ids.includes(filters.locationId)),
      ),
    [allUsers, filters],
  )
  const pageRows = filteredUsers.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  const [confirmDeactivateTarget, setConfirmDeactivateTarget] = useState<UserResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  const [resetPasswordTarget, setResetPasswordTarget] = useState<UserResponse | null>(null)
  const [newPassword, setNewPassword] = useState('')
  const [passwordError, setPasswordError] = useState<string | undefined>(undefined)
  const [resetting, setResetting] = useState(false)

  async function handleConfirmDeactivate() {
    if (!confirmDeactivateTarget) return
    setDeactivating(true)
    try {
      await deactivateUser(confirmDeactivateTarget.id)
      toast.success(`"${confirmDeactivateTarget.nombre}" fue desactivado.`)
      setConfirmDeactivateTarget(null)
      usersResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el usuario.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(user: UserResponse) {
    try {
      await activateUser(user.id)
      toast.success(`"${user.nombre}" fue activado.`)
      usersResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el usuario.'
      toast.error(message)
    }
  }

  function openResetPassword(user: UserResponse) {
    setNewPassword('')
    setPasswordError(undefined)
    setResetPasswordTarget(user)
  }

  async function handleConfirmResetPassword() {
    if (!resetPasswordTarget) return
    if (newPassword.length < 8) {
      setPasswordError('La contraseña debe tener al menos 8 caracteres')
      return
    }
    setResetting(true)
    try {
      await resetUserPassword(resetPasswordTarget.id, newPassword)
      toast.success(`Contraseña de "${resetPasswordTarget.nombre}" actualizada.`)
      setResetPasswordTarget(null)
    } catch (err) {
      setPasswordError(err instanceof ApiError ? err.message : 'No se pudo resetear la contraseña.')
    } finally {
      setResetting(false)
    }
  }

  const columns: Column<UserResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'email', header: 'Email', render: (row) => row.email },
    { key: 'rol', header: 'Rol', render: (row) => roleNameById.get(row.role_id) ?? '—' },
    { key: 'estado', header: 'Estado', render: (row) => <StatusBadge value={row.activo} /> },
  ]

  if (canManage) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => (
        <div className="flex flex-wrap justify-end gap-2">
          <Link
            to={`/usuarios/${row.id}/editar`}
            className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-100"
          >
            Editar
          </Link>
          {row.activo ? (
            <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmDeactivateTarget(row)}>
              Desactivar
            </Button>
          ) : (
            <Button type="button" variant="ghost" size="sm" onClick={() => handleActivate(row)}>
              Activar
            </Button>
          )}
          <PermissionGuard permission="users.reset_password">
            <Button type="button" variant="ghost" size="sm" onClick={() => openResetPassword(row)}>
              Resetear contraseña
            </Button>
          </PermissionGuard>
        </div>
      ),
    })
  }

  const loading = usersResource.loading || rolesResource.loading || locationsResource.loading
  const error = usersResource.error || rolesResource.error || locationsResource.error

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Usuarios"
        description="Personas con acceso al sistema y sus roles."
        action={
          <PermissionGuard permission="users.create">
            <Link
              to="/usuarios/nuevo"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo usuario
            </Link>
          </PermissionGuard>
        }
      />

      {!loading && !error && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Select
            label="Rol"
            value={filters.roleId}
            onChange={(event) => setFilters({ ...filters, roleId: event.target.value })}
            options={[{ value: '', label: 'Todos' }, ...roles.map((r) => ({ value: r.id, label: r.nombre }))]}
          />
          <Select
            label="Estado"
            value={filters.activo}
            onChange={(event) =>
              setFilters({ ...filters, activo: event.target.value as Filters['activo'] })
            }
            options={[
              { value: 'all', label: 'Todos' },
              { value: 'true', label: 'Activo' },
              { value: 'false', label: 'Inactivo' },
            ]}
          />
          <Select
            label="Local"
            value={filters.locationId}
            onChange={(event) => setFilters({ ...filters, locationId: event.target.value })}
            options={[
              { value: '', label: 'Todos' },
              ...locations.map((l) => ({ value: l.id, label: l.nombre })),
            ]}
          />
        </div>
      )}

      {loading && <LoadingState label="Cargando usuarios…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los usuarios."
          action={
            <Button variant="secondary" onClick={usersResource.reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && filteredUsers.length === 0 && (
        <EmptyState
          title={
            allUsers.length === 0 ? 'Todavía no hay usuarios configurados' : 'Ningún usuario coincide con los filtros'
          }
          description={
            allUsers.length === 0 ? 'Crea el primer usuario para empezar a operar.' : undefined
          }
          action={
            allUsers.length === 0 ? (
              <PermissionGuard permission="users.create">
                <Link
                  to="/usuarios/nuevo"
                  className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
                >
                  Crear el primero
                </Link>
              </PermissionGuard>
            ) : undefined
          }
        />
      )}

      {!loading && !error && filteredUsers.length > 0 && (
        <DataTable
          columns={columns}
          rows={pageRows}
          getRowKey={(row) => row.id}
          pagination={{
            page,
            pageSize: PAGE_SIZE,
            totalItems: filteredUsers.length,
            onPageChange: (nextPage) =>
              setPage(Math.min(Math.max(1, nextPage), computeTotalPages(filteredUsers.length, PAGE_SIZE))),
          }}
        />
      )}

      <ConfirmDialog
        open={confirmDeactivateTarget !== null}
        title="Desactivar usuario"
        description={
          confirmDeactivateTarget
            ? `¿Confirmas desactivar a "${confirmDeactivateTarget.nombre}"? Perderá acceso al sistema.`
            : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmDeactivateTarget(null)}
      />

      <ConfirmDialog
        open={resetPasswordTarget !== null}
        title="Resetear contraseña"
        description={
          resetPasswordTarget ? `Define una nueva contraseña para "${resetPasswordTarget.nombre}".` : undefined
        }
        confirmLabel="Resetear contraseña"
        tone="primary"
        isLoading={resetting}
        onConfirm={handleConfirmResetPassword}
        onCancel={() => setResetPasswordTarget(null)}
      >
        <Input
          label="Nueva contraseña"
          type="password"
          value={newPassword}
          onChange={(event) => {
            setNewPassword(event.target.value)
            setPasswordError(undefined)
          }}
          error={passwordError}
          autoComplete="new-password"
        />
      </ConfirmDialog>
    </div>
  )
}
