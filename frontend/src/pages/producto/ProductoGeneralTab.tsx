import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import {
  activateProduct,
  createProduct,
  deactivateProduct,
  listCategories,
  listKitchenStations,
  toggleProductAvailability,
  updateProduct,
} from '@/api/resources'
import type { ProductResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { Card, CardBody } from '@/components/ui/Card'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'

interface FormState {
  nombre: string
  sku: string
  category_id: string
  precio_venta: string
  requiere_preparacion: boolean
  kitchen_station_id: string
  tiene_receta: boolean
}

const EMPTY_FORM: FormState = {
  nombre: '',
  sku: '',
  category_id: '',
  precio_venta: '',
  requiere_preparacion: true,
  kitchen_station_id: '',
  tiene_receta: false,
}

function toFormState(product: ProductResponse): FormState {
  return {
    nombre: product.nombre,
    sku: product.sku,
    category_id: product.category_id,
    precio_venta: product.precio_venta,
    requiere_preparacion: product.requiere_preparacion,
    kitchen_station_id: product.kitchen_station_id ?? '',
    tiene_receta: product.tiene_receta,
  }
}

interface ProductoGeneralTabProps {
  /** `null` cuando se está creando un producto nuevo. */
  product: ProductResponse | null
  onCreated: (product: ProductResponse) => void
  onSaved: () => void
}

export function ProductoGeneralTab({ product, onCreated, onSaved }: ProductoGeneralTabProps) {
  const toast = useToast()
  const { hasPermission } = useAuth()
  const canManage = hasPermission('products.manage')
  const isNew = product === null
  const fieldsDisabled = !canManage

  const categoriesResource = useApiResource(() => listCategories({ limit: 200 }), true)
  const categories = useMemo(() => categoriesResource.data?.items ?? [], [categoriesResource.data])

  const stationsResource = useApiResource(() => listKitchenStations({ limit: 200 }), true)
  const stations = useMemo(() => stationsResource.data?.items ?? [], [stationsResource.data])

  const [form, setForm] = useState<FormState>(product ? toFormState(product) : EMPTY_FORM)
  useEffect(() => {
    if (product) setForm(toFormState(product))
  }, [product])

  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [togglingDisponible, setTogglingDisponible] = useState(false)
  const [confirmDeactivate, setConfirmDeactivate] = useState(false)
  const [deactivating, setDeactivating] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const errors: Record<string, string> = {}
    if (!form.nombre.trim()) errors.nombre = 'El nombre es obligatorio'
    if (!form.sku.trim()) errors.sku = 'El SKU es obligatorio'
    if (!form.category_id) errors.category_id = 'Debe seleccionar una categoría'
    const precio = Number(form.precio_venta)
    if (!form.precio_venta.trim() || !Number.isFinite(precio) || precio <= 0) {
      errors.precio_venta = 'El precio debe ser mayor a 0'
    }
    if (form.requiere_preparacion && !form.kitchen_station_id) {
      errors.kitchen_station_id = 'Selecciona una estación, o marca "no requiere preparación"'
    }
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setSaving(true)
    try {
      const payload = {
        nombre: form.nombre.trim(),
        sku: form.sku.trim(),
        category_id: form.category_id,
        precio_venta: form.precio_venta.trim(),
        requiere_preparacion: form.requiere_preparacion,
        kitchen_station_id: form.requiere_preparacion ? form.kitchen_station_id || null : null,
        tiene_receta: form.tiene_receta,
      }
      if (isNew) {
        const created = await createProduct(payload)
        toast.success('Producto creado correctamente.')
        onCreated(created)
      } else {
        await updateProduct(product.id, payload)
        toast.success('Producto actualizado correctamente.')
        onSaved()
      }
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        const lower = message.toLowerCase()
        if (lower.includes('sku')) setFieldErrors((prev) => ({ ...prev, sku: message }))
        else if (lower.includes('precio')) setFieldErrors((prev) => ({ ...prev, precio_venta: message }))
        else if (lower.includes('categoría')) setFieldErrors((prev) => ({ ...prev, category_id: message }))
        else if (lower.includes('estación')) setFieldErrors((prev) => ({ ...prev, kitchen_station_id: message }))
        else setFormError(message)
      } else {
        setFormError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleToggleDisponible() {
    if (!product) return
    setTogglingDisponible(true)
    try {
      await toggleProductAvailability(product.id)
      onSaved()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo cambiar la disponibilidad.'
      toast.error(message)
    } finally {
      setTogglingDisponible(false)
    }
  }

  async function handleConfirmDeactivate() {
    if (!product) return
    setDeactivating(true)
    try {
      await deactivateProduct(product.id)
      toast.success('Producto desactivado.')
      setConfirmDeactivate(false)
      onSaved()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el producto.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate() {
    if (!product) return
    try {
      await activateProduct(product.id)
      toast.success('Producto activado.')
      onSaved()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el producto.'
      toast.error(message)
    }
  }

  return (
    <Card>
      <CardBody>
        <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          {!isNew && (
            <div className="flex flex-wrap items-center gap-4 rounded-md bg-gray-50 px-3 py-2">
              <div className="flex items-center gap-2">
                <span className="text-sm text-gray-600">Estado:</span>
                <StatusBadge value={product.activo} />
                {canManage &&
                  (product.activo ? (
                    <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmDeactivate(true)}>
                      Desactivar
                    </Button>
                  ) : (
                    <Button type="button" variant="ghost" size="sm" onClick={handleActivate}>
                      Activar
                    </Button>
                  ))}
              </div>
              <div className="flex items-center gap-2">
                <span className="text-sm text-gray-600">Disponibilidad:</span>
                <StatusBadge kind="disponible" value={product.disponible} />
                {canManage && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    isLoading={togglingDisponible}
                    onClick={handleToggleDisponible}
                  >
                    {product.disponible ? 'Marcar no disponible' : 'Marcar disponible'}
                  </Button>
                )}
              </div>
            </div>
          )}

          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={fieldErrors.nombre}
            disabled={saving || fieldsDisabled}
            required
          />
          <Input
            label="SKU"
            value={form.sku}
            onChange={(event) => setForm({ ...form, sku: event.target.value })}
            error={fieldErrors.sku}
            disabled={saving || fieldsDisabled}
            required
          />
          <Select
            label="Categoría"
            value={form.category_id}
            onChange={(event) => setForm({ ...form, category_id: event.target.value })}
            error={fieldErrors.category_id}
            disabled={saving || fieldsDisabled}
            options={[
              { value: '', label: 'Selecciona una categoría' },
              ...categories.map((c) => ({ value: c.id, label: c.nombre })),
            ]}
          />
          <Input
            label="Precio de venta"
            type="number"
            value={form.precio_venta}
            onChange={(event) => setForm({ ...form, precio_venta: event.target.value })}
            error={fieldErrors.precio_venta}
            disabled={saving || fieldsDisabled}
            required
          />

          <label className="flex items-center gap-2 text-sm text-gray-700">
            <input
              type="checkbox"
              checked={!form.requiere_preparacion}
              onChange={(event) =>
                setForm({
                  ...form,
                  requiere_preparacion: !event.target.checked,
                  kitchen_station_id: event.target.checked ? '' : form.kitchen_station_id,
                })
              }
              disabled={saving || fieldsDisabled}
              className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
            />
            No requiere preparación (ej. bebida embotellada)
          </label>

          {form.requiere_preparacion && (
            <Select
              label="Estación de cocina"
              value={form.kitchen_station_id}
              onChange={(event) => setForm({ ...form, kitchen_station_id: event.target.value })}
              error={fieldErrors.kitchen_station_id}
              disabled={saving || fieldsDisabled}
              options={[
                { value: '', label: 'Selecciona una estación' },
                ...stations.map((s) => ({ value: s.id, label: s.nombre })),
              ]}
            />
          )}

          <label className="flex items-center gap-2 text-sm text-gray-700">
            <input
              type="checkbox"
              checked={form.tiene_receta}
              onChange={(event) => setForm({ ...form, tiene_receta: event.target.checked })}
              disabled={saving || fieldsDisabled}
              className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
            />
            Tiene receta (informativo — se carga en el Módulo de Recetas)
          </label>

          {formError && (
            <p role="alert" className="text-sm text-red-600">
              {formError}
            </p>
          )}

          {canManage && (
            <div className="flex justify-end">
              <Button type="submit" isLoading={saving}>
                Guardar
              </Button>
            </div>
          )}
        </form>
      </CardBody>

      <ConfirmDialog
        open={confirmDeactivate}
        title="Desactivar producto"
        description={
          product
            ? `¿Confirmas desactivar "${product.nombre}"? Dejará de poder venderse nuevamente desde el POS.`
            : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmDeactivate(false)}
      />
    </Card>
  )
}
