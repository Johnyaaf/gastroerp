import { useEffect, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ApiError } from '@/api/client'
import {
  createPurchase,
  getPurchase,
  getPurchaseOrder,
  listPurchases,
  type CreatePurchasePayload,
  type PurchaseReceiptItemInputPayload,
} from '@/api/resources'
import type { PurchaseOrderDetailResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useSupplierLookup } from '@/hooks/useSupplierLookup'
import { useIngredientLookup } from '@/hooks/useIngredientLookup'
import { calculatePurchaseOrderProgress } from '@/lib/purchaseOrderProgress'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Card, CardBody } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'

interface ItemRow {
  key: string
  ingredient_id: string
  cantidad_recibida: string
  costo_unitario_real: string
}

function newRow(): ItemRow {
  return { key: crypto.randomUUID(), ingredient_id: '', cantidad_recibida: '', costo_unitario_real: '' }
}

interface FormState {
  location_id: string
  supplier_id: string
  fecha: string
  numero_documento: string
  items: ItemRow[]
}

interface FieldErrors {
  location_id?: string
  supplier_id?: string
  fecha?: string
  items?: string
  rows: Record<string, { ingredient_id?: string; cantidad_recibida?: string; costo_unitario_real?: string }>
}

function validate(form: FormState): { errors: FieldErrors; valid: boolean } {
  const errors: FieldErrors = { rows: {} }

  if (!form.location_id) errors.location_id = 'Debe seleccionar un local'
  if (!form.supplier_id) errors.supplier_id = 'Debe seleccionar un proveedor'
  if (!form.fecha) errors.fecha = 'La fecha es obligatoria'
  if (form.items.length === 0) errors.items = 'La recepción debe tener al menos un ítem recibido'

  for (const row of form.items) {
    const rowErrors: { ingredient_id?: string; cantidad_recibida?: string; costo_unitario_real?: string } = {}
    if (!row.ingredient_id) rowErrors.ingredient_id = 'Debe seleccionar un ingrediente'
    const cantidad = Number(row.cantidad_recibida)
    if (!row.cantidad_recibida.trim() || !Number.isFinite(cantidad) || cantidad <= 0) {
      rowErrors.cantidad_recibida = 'Debe ser mayor a 0'
    }
    const costo = Number(row.costo_unitario_real)
    if (!row.costo_unitario_real.trim() || !Number.isFinite(costo) || costo < 0) {
      rowErrors.costo_unitario_real = 'No puede ser negativo'
    }
    if (Object.keys(rowErrors).length > 0) errors.rows[row.key] = rowErrors
  }

  const valid =
    !errors.location_id && !errors.supplier_id && !errors.fecha && !errors.items && Object.keys(errors.rows).length === 0
  return { errors, valid }
}

function toPayloadItems(items: ItemRow[]): PurchaseReceiptItemInputPayload[] {
  return items.map((row) => ({
    ingredient_id: row.ingredient_id,
    cantidad_recibida: row.cantidad_recibida.trim(),
    costo_unitario_real: row.costo_unitario_real.trim(),
  }))
}

/**
 * Alta de Recepción (12_MODULE_05_SPEC.md v1.2 §D, §H;
 * 13_FRONTEND_MODULE_05_SPEC.md §F.3, Bloque 3): dos entradas.
 *
 * Con orden vinculada (llega por `router state` desde el botón "Recibir"
 * de `OrdenCompraFormPage`, Bloque 2): `location_id`/`supplier_id` se
 * copian de la orden y quedan de solo lectura — el backend NUNCA los
 * hereda solo, solo valida que coincidan (§M punto 3, verificado contra
 * el OpenAPI real) — si el frontend no los bloqueara, cualquier edición
 * accidental garantizaría un 422. Las líneas pendientes se pre-cargan
 * como sugerencia reutilizando `calculatePurchaseOrderProgress` (mismo
 * cálculo que el seguimiento pedido/recibido de la orden, Bloque 2) —
 * editable, la cantidad recibida real no tiene que coincidir con lo
 * pedido.
 *
 * Sin orden vinculada: alta libre, proveedor/local elegibles, sin
 * restricción de qué ingrediente se puede recibir.
 */
export function RecepcionFormPage() {
  const routerLocation = useLocation()
  const navigate = useNavigate()
  const toast = useToast()
  const preselectedOrderId =
    (routerLocation.state as { purchaseOrderId?: string } | null)?.purchaseOrderId ?? null

  const { locations, selectedLocationId } = useActiveLocation()
  const { suppliers } = useSupplierLookup()
  const { ingredients } = useIngredientLookup()

  const [order, setOrder] = useState<PurchaseOrderDetailResponse | null>(null)
  const [loadingOrder, setLoadingOrder] = useState(Boolean(preselectedOrderId))
  const [orderError, setOrderError] = useState<'forbidden' | 'failed' | null>(null)
  const [formReady, setFormReady] = useState(!preselectedOrderId)

  const [form, setForm] = useState<FormState>({
    location_id: preselectedOrderId ? '' : (selectedLocationId ?? ''),
    supplier_id: '',
    fecha: '',
    numero_documento: '',
    items: [],
  })
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({ rows: {} })
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!preselectedOrderId) return
    let cancelled = false
    setLoadingOrder(true)
    setOrderError(null)
    void (async () => {
      try {
        const loadedOrder = await getPurchaseOrder(preselectedOrderId)
        const purchasesPage = await listPurchases({ purchase_order_id: preselectedOrderId, limit: 200 })
        const details = await Promise.all(purchasesPage.items.map((purchase) => getPurchase(purchase.id)))
        const receiptItems = details.flatMap((detail) => detail.items)
        const progress = calculatePurchaseOrderProgress(loadedOrder.items, receiptItems)
        const pendingRows: ItemRow[] = progress
          .filter((row) => row.pendiente > 0)
          .map((row) => {
            const matchingOrderItem = loadedOrder.items.find((item) => item.ingredient_id === row.ingredient_id)
            return {
              key: crypto.randomUUID(),
              ingredient_id: row.ingredient_id,
              cantidad_recibida: String(row.pendiente),
              costo_unitario_real: matchingOrderItem?.costo_unitario_estimado ?? '',
            }
          })
        if (cancelled) return
        setOrder(loadedOrder)
        setForm({
          location_id: loadedOrder.location_id,
          supplier_id: loadedOrder.supplier_id,
          fecha: '',
          numero_documento: '',
          items: pendingRows,
        })
        setFormReady(true)
      } catch (err) {
        if (cancelled) return
        const isForbidden = err instanceof ApiError && err.status === 403
        setOrderError(isForbidden ? 'forbidden' : 'failed')
      } finally {
        if (!cancelled) setLoadingOrder(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [preselectedOrderId])

  if (preselectedOrderId && (loadingOrder || !formReady)) {
    return <LoadingState label="Cargando datos de la orden de compra…" />
  }

  if (preselectedOrderId && orderError) {
    return (
      <ErrorState
        description={
          orderError === 'forbidden'
            ? 'No tienes permiso para ver esta orden de compra.'
            : 'No se pudo cargar la orden de compra vinculada.'
        }
      />
    )
  }

  const isLinkedToOrder = order !== null

  function addRow() {
    setForm((prev) => ({ ...prev, items: [...prev.items, newRow()] }))
  }

  function removeRow(key: string) {
    setForm((prev) => ({ ...prev, items: prev.items.filter((row) => row.key !== key) }))
  }

  function updateRow(key: string, patch: Partial<ItemRow>) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    }))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const { errors, valid } = validate(form)
    setFieldErrors(errors)
    if (!valid) return

    setSaving(true)
    try {
      const payload: CreatePurchasePayload = {
        location_id: form.location_id,
        supplier_id: form.supplier_id,
        fecha: form.fecha,
        purchase_order_id: preselectedOrderId ?? undefined,
        numero_documento: form.numero_documento.trim() || null,
        items: toPayloadItems(form.items),
      }
      const created = await createPurchase(payload)
      toast.success('Recepción registrada correctamente.')
      navigate(`/recepciones/${created.id}`, { replace: true })
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.',
      )
    } finally {
      setSaving(false)
    }
  }

  const locationOptions = [
    { value: '', label: 'Selecciona un local' },
    ...locations.map((location) => ({ value: location.id, label: location.nombre })),
  ]
  const supplierOptions = [
    { value: '', label: 'Selecciona un proveedor' },
    ...suppliers.map((supplier) => ({ value: supplier.id, label: supplier.nombre })),
  ]
  const ingredientOptions = [
    { value: '', label: 'Selecciona un ingrediente' },
    ...ingredients.map((ingredient) => ({ value: ingredient.id, label: ingredient.nombre })),
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Nueva recepción"
        description={
          isLinkedToOrder
            ? 'Local y proveedor tomados de la orden de compra — no se pueden cambiar acá.'
            : 'Recepción sin orden de compra previa (compra spot).'
        }
      />

      <Card>
        <CardBody>
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Select
                label="Local"
                value={form.location_id}
                onChange={(event) => setForm({ ...form, location_id: event.target.value })}
                error={fieldErrors.location_id}
                disabled={isLinkedToOrder || saving}
                options={locationOptions}
              />
              <Select
                label="Proveedor"
                value={form.supplier_id}
                onChange={(event) => setForm({ ...form, supplier_id: event.target.value })}
                error={fieldErrors.supplier_id}
                disabled={isLinkedToOrder || saving}
                options={supplierOptions}
              />
              <Input
                label="Fecha"
                type="date"
                value={form.fecha}
                onChange={(event) => setForm({ ...form, fecha: event.target.value })}
                error={fieldErrors.fecha}
                disabled={saving}
                required
              />
              <Input
                label="N° de documento"
                value={form.numero_documento}
                onChange={(event) => setForm({ ...form, numero_documento: event.target.value })}
                disabled={saving}
                hint="Opcional — folio de factura o guía del proveedor."
              />
            </div>

            <div className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-gray-700">Ítems recibidos</span>
                <Button type="button" variant="secondary" size="sm" onClick={addRow} disabled={saving}>
                  Agregar ítem
                </Button>
              </div>
              {fieldErrors.items && (
                <p role="alert" className="text-sm text-red-600">
                  {fieldErrors.items}
                </p>
              )}
              {form.items.length === 0 && (
                <p className="text-sm text-gray-500">Todavía no hay ítems agregados.</p>
              )}
              {form.items.map((row, index) => {
                const rowErrors = fieldErrors.rows[row.key] ?? {}
                return (
                  <div key={row.key} className="flex flex-col gap-2 rounded-md border border-gray-200 p-3">
                    <Select
                      label={`Ingrediente ${index + 1}`}
                      value={row.ingredient_id}
                      onChange={(event) => updateRow(row.key, { ingredient_id: event.target.value })}
                      error={rowErrors.ingredient_id}
                      disabled={saving}
                      options={ingredientOptions}
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        label="Cantidad recibida"
                        type="number"
                        step="0.0001"
                        min={0}
                        value={row.cantidad_recibida}
                        onChange={(event) => updateRow(row.key, { cantidad_recibida: event.target.value })}
                        error={rowErrors.cantidad_recibida}
                        disabled={saving}
                      />
                      <Input
                        label="Costo unitario real"
                        type="number"
                        step="0.01"
                        min={0}
                        value={row.costo_unitario_real}
                        onChange={(event) => updateRow(row.key, { costo_unitario_real: event.target.value })}
                        error={rowErrors.costo_unitario_real}
                        disabled={saving}
                      />
                    </div>
                    <div className="flex justify-end">
                      <Button type="button" variant="ghost" size="sm" onClick={() => removeRow(row.key)} disabled={saving}>
                        Quitar
                      </Button>
                    </div>
                  </div>
                )
              })}
            </div>

            {formError && (
              <p role="alert" className="text-sm text-red-600">
                {formError}
              </p>
            )}

            <div className="flex justify-end">
              <Button type="submit" isLoading={saving}>
                Registrar recepción
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  )
}
