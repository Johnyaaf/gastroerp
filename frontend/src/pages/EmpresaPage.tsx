import { useEffect, useState, type FormEvent } from 'react'
import { ApiError } from '@/api/client'
import { getCompany, updateCompany } from '@/api/resources'
import type { CompanyResponse } from '@/api/types'
import { isValidRut } from '@/lib/rut'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Card, CardBody } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'

interface CompanyFormState {
  razon_social: string
  rut: string
  nombre_comercial: string
  activo: boolean
}

function toFormState(company: CompanyResponse): CompanyFormState {
  return {
    razon_social: company.razon_social,
    rut: company.rut,
    nombre_comercial: company.nombre_comercial ?? '',
    activo: company.activo,
  }
}

/**
 * Pantalla Empresa (05_FRONTEND_MODULE_01_SPEC.md §2.3): formulario único,
 * un solo registro, sin lista. No usa `useApiResource` (pensado para lecturas
 * simples de solo mostrar, sin reintento) porque esta pantalla necesita
 * reintento real tras un error y sincronizar el formulario con la respuesta
 * del PATCH — se maneja el fetch localmente en su lugar.
 */
export function EmpresaPage() {
  const toast = useToast()
  const [loadState, setLoadState] = useState<'loading' | 'error' | 'ready'>('loading')
  const [reloadToken, setReloadToken] = useState(0)
  const [form, setForm] = useState<CompanyFormState | null>(null)
  const [fieldErrors, setFieldErrors] = useState<{ razon_social?: string; rut?: string }>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let cancelled = false
    setLoadState('loading')
    getCompany()
      .then((company) => {
        if (cancelled) return
        setForm(toFormState(company))
        setLoadState('ready')
      })
      .catch(() => {
        if (!cancelled) setLoadState('error')
      })
    return () => {
      cancelled = true
    }
  }, [reloadToken])

  if (loadState === 'loading') {
    return <LoadingState label="Cargando datos de la empresa…" />
  }

  if (loadState === 'error' || !form) {
    return (
      <ErrorState
        description="No se pudo cargar la información de la empresa."
        action={
          <Button variant="secondary" onClick={() => setReloadToken((token) => token + 1)}>
            Reintentar
          </Button>
        }
      />
    )
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setFormError(null)

    const nextFieldErrors: typeof fieldErrors = {}
    if (!form.razon_social.trim()) nextFieldErrors.razon_social = 'La razón social es obligatoria'
    if (!isValidRut(form.rut)) nextFieldErrors.rut = 'RUT inválido'
    setFieldErrors(nextFieldErrors)
    if (Object.keys(nextFieldErrors).length > 0) return

    setSaving(true)
    try {
      const updated = await updateCompany({
        razon_social: form.razon_social.trim(),
        rut: form.rut.trim(),
        nombre_comercial: form.nombre_comercial.trim() || null,
        activo: form.activo,
      })
      setForm(toFormState(updated))
      toast.success('Empresa actualizada correctamente.')
    } catch (error) {
      if (error instanceof ApiError) {
        const message = error.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('razón social')) {
          setFieldErrors({ razon_social: message })
        } else if (message.toLowerCase().includes('rut')) {
          setFieldErrors({ rut: message })
        } else {
          setFormError(message)
        }
      } else {
        setFormError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <PageHeader title="Empresa" description="Datos generales de tu empresa." />

      <Card>
        <CardBody>
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="Razón social"
              value={form.razon_social}
              onChange={(event) => setForm({ ...form, razon_social: event.target.value })}
              error={fieldErrors.razon_social}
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
              label="Nombre comercial"
              value={form.nombre_comercial}
              onChange={(event) => setForm({ ...form, nombre_comercial: event.target.value })}
              disabled={saving}
            />
            <Select
              label="Estado"
              value={form.activo ? 'true' : 'false'}
              onChange={(event) => setForm({ ...form, activo: event.target.value === 'true' })}
              options={[
                { value: 'true', label: 'Activa' },
                { value: 'false', label: 'Inactiva' },
              ]}
              disabled={saving}
            />

            {formError && (
              <p role="alert" className="text-sm text-red-600">
                {formError}
              </p>
            )}

            <div className="flex justify-end">
              <Button type="submit" isLoading={saving}>
                Guardar cambios
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  )
}
