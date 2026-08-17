import { useEffect, useState } from 'react'
import { useAuth } from '@/auth/AuthContext'
import { getRolePermissions, listRoles, updateRolePermissions } from '@/api/resources'
import { ApiError } from '@/api/client'
import { useApiResource } from '@/hooks/useApiResource'
import { groupPermissions } from '@/lib/permissions'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Card, CardBody } from '@/components/ui/Card'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'

const ADMIN_ROLE_CODE = 'ADMIN'
const PERMISSION_GROUPS = groupPermissions()
const ALL_CODES = PERMISSION_GROUPS.flatMap((g) => g.permissions.map((p) => p.code))

/**
 * Pantalla Roles y permisos (05_FRONTEND_MODULE_01_SPEC.md §2.6): lista de
 * los 6 roles del sistema (siempre ≤6, sin paginación) + matriz de
 * checkboxes por los 31 permisos reales agrupados por entidad
 * (lib/permissions.ts — ver esa nota sobre el conteo real vs. la cita
 * desactualizada de la spec).
 */
export function RolesPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canEditPermissions = hasPermission('roles.manage_permissions')

  const rolesResource = useApiResource(() => listRoles({ limit: 50 }), true)
  const roles = rolesResource.data?.items ?? []

  const [selectedRoleId, setSelectedRoleId] = useState<string | null>(null)
  const selectedRole = roles.find((r) => r.id === selectedRoleId) ?? null
  const isAdminRole = selectedRole?.code === ADMIN_ROLE_CODE

  const permissionsResource = useApiResource(
    () => getRolePermissions(selectedRoleId!),
    selectedRoleId !== null,
    [selectedRoleId],
  )

  const [checked, setChecked] = useState<Set<string>>(new Set())
  useEffect(() => {
    if (isAdminRole) {
      setChecked(new Set(ALL_CODES))
      return
    }
    if (permissionsResource.data) {
      setChecked(new Set(permissionsResource.data.permissions))
    }
  }, [permissionsResource.data, isAdminRole])

  const [confirmOpen, setConfirmOpen] = useState(false)
  const [saving, setSaving] = useState(false)

  const originalCodes = new Set(permissionsResource.data?.permissions ?? [])
  const hasChanges =
    checked.size !== originalCodes.size || [...checked].some((code) => !originalCodes.has(code))
  const canSave = canEditPermissions && !isAdminRole

  function toggle(code: string) {
    if (!canSave) return
    setChecked((prev) => {
      const next = new Set(prev)
      if (next.has(code)) next.delete(code)
      else next.add(code)
      return next
    })
  }

  async function handleConfirmSave() {
    if (!selectedRoleId) return
    setSaving(true)
    try {
      await updateRolePermissions(selectedRoleId, [...checked])
      toast.success(
        'Permisos actualizados. Los cambios aplican de inmediato a los usuarios con este rol, incluso si ya tienen sesión iniciada.',
      )
      setConfirmOpen(false)
      permissionsResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudieron guardar los permisos.'
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  if (rolesResource.loading) {
    return <LoadingState label="Cargando roles…" />
  }

  if (rolesResource.error) {
    return (
      <ErrorState
        description="No se pudieron cargar los roles."
        action={
          <Button variant="secondary" onClick={rolesResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Roles y permisos" description="Matriz de permisos por rol del sistema." />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_1fr]">
        <Card>
          <CardBody className="flex flex-col gap-1 p-2">
            {roles.map((role) => (
              <button
                key={role.id}
                type="button"
                onClick={() => setSelectedRoleId(role.id)}
                className={`rounded-md px-3 py-2 text-left text-sm font-medium transition-colors ${
                  role.id === selectedRoleId
                    ? 'bg-brand-50 text-brand-700'
                    : 'text-gray-700 hover:bg-gray-100'
                }`}
              >
                {role.nombre}
              </button>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardBody>
            {!selectedRole && (
              <p className="py-8 text-center text-sm text-gray-500">
                Selecciona un rol para ver su matriz de permisos.
              </p>
            )}

            {selectedRole && permissionsResource.loading && (
              <LoadingState label="Cargando permisos…" />
            )}

            {selectedRole && !permissionsResource.loading && permissionsResource.error && (
              <ErrorState
                description="No se pudieron cargar los permisos de este rol."
                action={
                  <Button variant="secondary" onClick={permissionsResource.reload}>
                    Reintentar
                  </Button>
                }
              />
            )}

            {selectedRole && !permissionsResource.loading && !permissionsResource.error && (
              <div className="flex flex-col gap-6">
                {isAdminRole && (
                  <p className="rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-600">
                    ADMIN siempre tiene todos los permisos, no editable.
                  </p>
                )}
                {!canEditPermissions && !isAdminRole && (
                  <p className="rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-600">
                    Solo lectura: tu rol no puede editar la matriz de permisos.
                  </p>
                )}

                {PERMISSION_GROUPS.map((group) => (
                  <fieldset key={group.group} className="flex flex-col gap-2">
                    <legend className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                      {group.group}
                    </legend>
                    {group.permissions.map((permission) => (
                      <label
                        key={permission.code}
                        className={`flex items-center gap-2 text-sm text-gray-700 ${
                          canSave ? '' : 'opacity-70'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked.has(permission.code)}
                          disabled={!canSave}
                          onChange={() => toggle(permission.code)}
                          className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                        />
                        {permission.label}
                      </label>
                    ))}
                  </fieldset>
                ))}

                {canSave && (
                  <div className="flex justify-end border-t border-gray-200 pt-4">
                    <Button type="button" onClick={() => setConfirmOpen(true)} disabled={!hasChanges}>
                      Guardar cambios
                    </Button>
                  </div>
                )}
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        title="Guardar cambios de permisos"
        description={
          selectedRole
            ? `¿Confirmas cambiar los permisos del rol ${selectedRole.nombre}? Afecta a todos los usuarios con este rol.`
            : undefined
        }
        confirmLabel="Guardar cambios"
        tone="primary"
        isLoading={saving}
        onConfirm={handleConfirmSave}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  )
}
