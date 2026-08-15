import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import { createUser, getUser, listLocations, listRoles, updateUser } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Card, CardBody } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'

const ADMIN_ROLE_CODE = 'ADMIN'

interface FormState {
  nombre: string
  email: string
  password: string
  role_id: string
  location_ids: string[]
}

const EMPTY_FORM: FormState = { nombre: '', email: '', password: '', role_id: '', location_ids: [] }

/**
 * Formulario de Usuarios en página completa, no Drawer
 * (05_FRONTEND_MODULE_01_SPEC.md §2.5: "tiene demasiados campos
 * relacionados — roles, locales autorizados — para un drawer angosto").
 * Comparte componente entre crear y editar según haya `:userId` en la ruta.
 */
export function UsuarioFormPage() {
  const { userId } = useParams<{ userId: string }>()
  const isEdit = Boolean(userId)
  const navigate = useNavigate()
  const toast = useToast()
  const { me } = useAuth()
  const isActingAdmin = me?.is_admin ?? false

  const rolesResource = useApiResource(() => listRoles({ limit: 50 }), true)
  const locationsResource = useApiResource(() => listLocations({ limit: 200 }), true)
  const userResource = useApiResource(() => getUser(userId!), isEdit, [userId])

  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  // Se envía en el PATCH solo si cambió (ver más abajo): si un GERENTE abre
  // el formulario de un usuario que YA es ADMIN sin tocar el selector de
  // rol, no se debe reenviar ese role_id — el backend rechaza cualquier
  // asignación de ADMIN por un GERENTE, incluso "dejarlo como estaba".
  const [originalRoleId, setOriginalRoleId] = useState<string | null>(null)
  const [initialized, setInitialized] = useState(!isEdit)

  useEffect(() => {
    if (isEdit && userResource.data && !initialized) {
      setForm({
        nombre: userResource.data.nombre,
        email: userResource.data.email,
        password: '',
        role_id: userResource.data.role_id,
        location_ids: userResource.data.location_ids,
      })
      setOriginalRoleId(userResource.data.role_id)
      setInitialized(true)
    }
  }, [isEdit, userResource.data, initialized])

  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const roles = rolesResource.data?.items ?? []
  const selectableRoles = isActingAdmin ? roles : roles.filter((r) => r.code !== ADMIN_ROLE_CODE)
  const locations = locationsResource.data?.items ?? []

  function toggleLocation(id: string) {
    setForm((prev) => ({
      ...prev,
      location_ids: prev.location_ids.includes(id)
        ? prev.location_ids.filter((x) => x !== id)
        : [...prev.location_ids, id],
    }))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const errors: Record<string, string> = {}
    if (!form.nombre.trim()) errors.nombre = 'El nombre es obligatorio'
    if (!isEdit) {
      if (!form.email.trim()) errors.email = 'El email es obligatorio'
      if (form.password.length < 8) errors.password = 'La contraseña debe tener al menos 8 caracteres'
    }
    if (!form.role_id) errors.role_id = 'Selecciona un rol'
    if (form.location_ids.length === 0) errors.location_ids = 'Debe asignar al menos un local'
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setSaving(true)
    try {
      if (isEdit) {
        await updateUser(userId!, {
          nombre: form.nombre.trim(),
          role_id: form.role_id !== originalRoleId ? form.role_id : undefined,
          location_ids: form.location_ids,
        })
        toast.success('Usuario actualizado correctamente.')
      } else {
        await createUser({
          nombre: form.nombre.trim(),
          email: form.email.trim(),
          password: form.password,
          role_id: form.role_id,
          location_ids: form.location_ids,
        })
        toast.success('Usuario creado correctamente.')
      }
      navigate('/usuarios')
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        const lower = message.toLowerCase()
        if (lower.includes('email')) setFieldErrors((prev) => ({ ...prev, email: message }))
        else if (lower.includes('contraseña')) setFieldErrors((prev) => ({ ...prev, password: message }))
        else if (lower.includes('rol')) setFieldErrors((prev) => ({ ...prev, role_id: message }))
        else if (lower.includes('local')) setFieldErrors((prev) => ({ ...prev, location_ids: message }))
        else setFormError(message)
      } else {
        setFormError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  const loading = rolesResource.loading || locationsResource.loading || (isEdit && userResource.loading)

  if (loading) return <LoadingState label="Cargando…" />

  if (isEdit && userResource.error) {
    return (
      <ErrorState
        description="No se pudo cargar el usuario."
        action={
          <Button variant="secondary" onClick={userResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <PageHeader title={isEdit ? 'Editar usuario' : 'Nuevo usuario'} />

      <Card>
        <CardBody>
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="Nombre"
              value={form.nombre}
              onChange={(event) => setForm({ ...form, nombre: event.target.value })}
              error={fieldErrors.nombre}
              disabled={saving}
              required
            />
            <Input
              label="Email"
              type="email"
              value={form.email}
              onChange={(event) => setForm({ ...form, email: event.target.value })}
              error={fieldErrors.email}
              disabled={saving || isEdit}
              hint={isEdit ? 'El email no se puede modificar.' : undefined}
              required={!isEdit}
            />
            {!isEdit && (
              <Input
                label="Contraseña"
                type="password"
                value={form.password}
                onChange={(event) => setForm({ ...form, password: event.target.value })}
                error={fieldErrors.password}
                disabled={saving}
                autoComplete="new-password"
                required
              />
            )}
            <Select
              label="Rol"
              value={form.role_id}
              onChange={(event) => setForm({ ...form, role_id: event.target.value })}
              error={fieldErrors.role_id}
              disabled={saving}
              options={[
                { value: '', label: 'Selecciona un rol' },
                ...selectableRoles.map((r) => ({ value: r.id, label: r.nombre })),
              ]}
            />

            <fieldset className="flex flex-col gap-2">
              <legend className="text-sm font-medium text-gray-700">Locales autorizados</legend>
              {locations.map((location) => (
                <label key={location.id} className="flex items-center gap-2 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={form.location_ids.includes(location.id)}
                    onChange={() => toggleLocation(location.id)}
                    disabled={saving}
                    className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                  />
                  {location.nombre}
                </label>
              ))}
              {fieldErrors.location_ids && (
                <p role="alert" className="text-sm text-red-600">
                  {fieldErrors.location_ids}
                </p>
              )}
            </fieldset>

            {formError && (
              <p role="alert" className="text-sm text-red-600">
                {formError}
              </p>
            )}

            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => navigate('/usuarios')} disabled={saving}>
                Cancelar
              </Button>
              <Button type="submit" isLoading={saving}>
                Guardar
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  )
}
