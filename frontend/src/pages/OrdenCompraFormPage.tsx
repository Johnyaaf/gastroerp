import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import {
  cancelPurchaseOrder,
  createPurchaseOrder,
  getPurchaseOrder,
  getPurchase,
  listPurchases,
  sendPurchaseOrder,
  updatePurchaseOrder,
  type PurchaseItemInputPayload,
} from '@/api/resources'
import type { PurchaseOrderDetailResponse, PurchaseReceiptItemResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useSupplierLookup } from '@/hooks/useSupplierLookup'
import { useIngredientLookup } from '@/hooks/useIngredientLookup'
import { useApiResource } from '@/hooks/useApiResource'
import { formatDate } from '@/lib/datetime'
import { calculatePurchaseOrderProgress, type PurchaseOrderProgressRow } from '@/lib/purchaseOrderProgress'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { PurchaseOrderStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, ErrorState } from '@/components/ui/States'

interface ItemRow {
  key: string
  ingredient_id: string
  cantidad_pedida: string
  costo_unitario_estimado: string
}

function newRow(): ItemRow {
  return { key: crypto.randomUUID(), ingredient_id: '', cantidad_pedida: '', costo_unitario_estimado: '' }
}

interface FormState {
  location_id: string
  supplier_id: string
  fecha: string
  items: ItemRow[]
}

function emptyForm(defaultLocationId: string): FormState {
  return { location_id: defaultLocationId, supplier_id: '', fecha: '', items: [] }
}

function toFormState(order: PurchaseOrderDetailResponse): FormState {
  return {
    location_id: order.location_id,
    supplier_id: order.supplier_id,
    fecha: order.fecha,
    items: order.items.map((item) => ({
      key: item.id,
      ingredient_id: item.ingredient_id,
      cantidad_pedida: item.cantidad_pedida,
      costo_unitario_estimado: item.costo_unitario_estimado,
    })),
  }
}

interface FieldErrors {
  location_id?: string
  supplier_id?: string
  fecha?: string
  rows: Record<string, { ingredient_id?: string; cantidad_pedida?: string; costo_unitario_estimado?: string }>
}

function validate(form: FormState, requireLocation: boolean): { errors: FieldErrors; valid: boolean } {
  const errors: FieldErrors = { rows: {} }

  if (requireLocation && !form.location_id) errors.location_id = 'Debe seleccionar un local'
  if (!form.supplier_id) errors.supplier_id = 'Debe seleccionar un proveedor'
  if (!form.fecha) errors.fecha = 'La fecha es obligatoria'

  for (const row of form.items) {
    const rowErrors: { ingredient_id?: string; cantidad_pedida?: string; costo_unitario_estimado?: string } = {}
    if (!row.ingredient_id) rowErrors.ingredient_id = 'Debe seleccionar un ingrediente'
    const cantidad = Number(row.cantidad_pedida)
    if (!row.cantidad_pedida.trim() || !Number.isFinite(cantidad) || cantidad <= 0) {
      rowErrors.cantidad_pedida = 'Debe ser mayor a 0'
    }
    const costo = Number(row.costo_unitario_estimado)
    if (!row.costo_unitario_estimado.trim() || !Number.isFinite(costo) || costo < 0) {
      rowErrors.costo_unitario_estimado = 'No puede ser negativo'
    }
    if (Object.keys(rowErrors).length > 0) errors.rows[row.key] = rowErrors
  }

  const valid = !errors.location_id && !errors.supplier_id && !errors.fecha && Object.keys(errors.rows).length === 0
  return { errors, valid }
}

function toPayloadItems(items: ItemRow[]): PurchaseItemInputPayload[] {
  return items.map((row) => ({
    ingredient_id: row.ingredient_id,
    cantidad_pedida: row.cantidad_pedida.trim(),
    costo_unitario_estimado: row.costo_unitario_estimado.trim(),
  }))
}

/**
 * Detalle/formulario de Orden de Compra (12_MODULE_05_SPEC.md v1.2 §D, §E,
 * §H; 13_FRONTEND_MODULE_05_SPEC.md §F.2, Bloque 2): página completa, no
 * Drawer (§E, ya cerrado — "no entran cómodas ahí"), mismo patrón de rutas
 * `/nueva` + `/:id` que `ProductoFormPage`. `location_id` es editable SOLO
 * al crear (el backend nunca acepta cambiarlo vía `PATCH`, verificado
 * contra el OpenAPI real); el resto del formulario (proveedor, fecha,
 * ítems) es editable únicamente mientras `estado = borrador` — el backend
 * bloquea el `PATCH` completo (409) fuera de ese estado, no solo los
 * ítems, así que el frontend replica exactamente esa misma condición.
 */
export function OrdenCompraFormPage() {
  const { orderId } = useParams<{ orderId: string }>()
  const isNew = !orderId
  const navigate = useNavigate()
  const toast = useToast()
  const { hasPermission } = useAuth()
  const canManage = hasPermission('purchase_orders.manage')
  const canReceive = hasPermission('purchases.manage')

  const { locations, selectedLocationId } = useActiveLocation()
  const { suppliers, supplierNameById } = useSupplierLookup()
  const { ingredients, ingredientNameById } = useIngredientLookup()

  const orderResource = useApiResource(() => getPurchaseOrder(orderId!), !isNew, [orderId])
  const order = orderResource.data ?? null

  const [form, setForm] = useState<FormState>(() => emptyForm(selectedLocationId ?? ''))
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({ rows: {} })
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [sending, setSending] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [confirmCancel, setConfirmCancel] = useState(false)

  // `isNew` no necesita sincronizar nada (el form ya nace correcto).
  // En edición, el form debe quedar en null-ish hasta que el efecto lo
  // hidrate con los datos reales de `order` — sin este flag, hay un
  // render intermedio real (order ya disponible, efecto todavía no
  // corrió) donde el formulario se pintaría con `items: []` en vez de los
  // ítems reales de la orden, aunque sea por un instante.
  const [formReady, setFormReady] = useState(isNew)

  useEffect(() => {
    if (order) {
      setForm(toFormState(order))
      setFormReady(true)
    }
  }, [order])

  const [progress, setProgress] = useState<{
    loading: boolean
    error: 'forbidden' | 'failed' | null
    rows: PurchaseOrderProgressRow[]
  }>({ loading: false, error: null, rows: [] })

  useEffect(() => {
    if (!order) return
    let cancelled = false
    setProgress({ loading: true, error: null, rows: [] })
    void (async () => {
      try {
        const purchasesPage = await listPurchases({ purchase_order_id: order.id, limit: 200 })
        const details = await Promise.all(purchasesPage.items.map((purchase) => getPurchase(purchase.id)))
        const receiptItems: PurchaseReceiptItemResponse[] = details.flatMap((detail) => detail.items)
        const rows = calculatePurchaseOrderProgress(order.items, receiptItems)
        if (!cancelled) setProgress({ loading: false, error: null, rows })
      } catch (err) {
        if (cancelled) return
        const isForbidden = err instanceof ApiError && err.status === 403
        setProgress({ loading: false, error: isForbidden ? 'forbidden' : 'failed', rows: [] })
      }
    })()
    return () => {
      cancelled = true
    }
  }, [order])

  if (!isNew && (orderResource.loading || !formReady)) {
    return <LoadingState label="Cargando orden de compra…" />
  }

  if (!isNew && orderResource.error) {
    return (
      <ErrorState
        description="No se pudo cargar la orden de compra."
        action={
          <Button variant="secondary" onClick={orderResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  const isEditable = canManage && (isNew || order?.estado === 'borrador')
  const canSend = canManage && order?.estado === 'borrador'
  const canCancel = canManage && (order?.estado === 'borrador' || order?.estado === 'enviada')
  const canReceiveNow = canReceive && (order?.estado === 'enviada' || order?.estado === 'recibida_parcial')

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

    const { errors, valid } = validate(form, isNew)
    setFieldErrors(errors)
    if (!valid) return

    setSaving(true)
    try {
      if (isNew) {
        const created = await createPurchaseOrder({
          location_id: form.location_id,
          supplier_id: form.supplier_id,
          fecha: form.fecha,
          items: toPayloadItems(form.items),
        })
        toast.success('Orden de compra creada correctamente.')
        navigate(`/ordenes-compra/${created.id}`, { replace: true })
      } else if (order) {
        await updatePurchaseOrder(order.id, {
          supplier_id: form.supplier_id,
          fecha: form.fecha,
          items: toPayloadItems(form.items),
        })
        toast.success('Orden de compra actualizada correctamente.')
        orderResource.reload()
      }
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.',
      )
    } finally {
      setSaving(false)
    }
  }

  async function handleSend() {
    if (!order) return
    setSending(true)
    try {
      await sendPurchaseOrder(order.id)
      toast.success('Orden de compra enviada.')
      orderResource.reload()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo enviar la orden de compra.')
    } finally {
      setSending(false)
    }
  }

  async function handleConfirmCancel() {
    if (!order) return
    setCancelling(true)
    try {
      await cancelPurchaseOrder(order.id)
      toast.success('Orden de compra cancelada.')
      setConfirmCancel(false)
      orderResource.reload()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo cancelar la orden de compra.')
    } finally {
      setCancelling(false)
    }
  }

  function handleReceive() {
    if (!order) return
    navigate('/recepciones/nueva', { state: { purchaseOrderId: order.id } })
  }

  const orderLocationName = order
    ? (locations.find((location) => location.id === order.location_id)?.nombre ?? '—')
    : null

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
        title={isNew ? 'Nueva orden de compra' : `Orden de compra`}
        description={
          order
            ? `${supplierNameById.get(order.supplier_id) ?? '—'} · ${orderLocationName} · ${formatDate(order.fecha)}`
            : 'Se puede editar solo mientras esté en borrador.'
        }
        action={
          order ? <PurchaseOrderStatusBadge estado={order.estado} /> : undefined
        }
      />

      <Card>
        <CardBody>
          <form id="orden-compra-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Select
                label="Local"
                value={form.location_id}
                onChange={(event) => setForm({ ...form, location_id: event.target.value })}
                error={fieldErrors.location_id}
                disabled={!isNew || saving}
                options={locationOptions}
              />
              <Select
                label="Proveedor"
                value={form.supplier_id}
                onChange={(event) => setForm({ ...form, supplier_id: event.target.value })}
                error={fieldErrors.supplier_id}
                disabled={!isEditable || saving}
                options={supplierOptions}
              />
              <Input
                label="Fecha"
                type="date"
                value={form.fecha}
                onChange={(event) => setForm({ ...form, fecha: event.target.value })}
                error={fieldErrors.fecha}
                disabled={!isEditable || saving}
                required
              />
            </div>

            <div className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-gray-700">Ítems pedidos</span>
                {isEditable && (
                  <Button type="button" variant="secondary" size="sm" onClick={addRow}>
                    Agregar ítem
                  </Button>
                )}
              </div>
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
                      disabled={!isEditable || saving}
                      options={ingredientOptions}
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        label="Cantidad pedida"
                        type="number"
                        step="0.0001"
                        min={0}
                        value={row.cantidad_pedida}
                        onChange={(event) => updateRow(row.key, { cantidad_pedida: event.target.value })}
                        error={rowErrors.cantidad_pedida}
                        disabled={!isEditable || saving}
                      />
                      <Input
                        label="Costo unitario estimado"
                        type="number"
                        step="0.01"
                        min={0}
                        value={row.costo_unitario_estimado}
                        onChange={(event) => updateRow(row.key, { costo_unitario_estimado: event.target.value })}
                        error={rowErrors.costo_unitario_estimado}
                        disabled={!isEditable || saving}
                      />
                    </div>
                    {isEditable && (
                      <div className="flex justify-end">
                        <Button type="button" variant="ghost" size="sm" onClick={() => removeRow(row.key)}>
                          Quitar
                        </Button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>

            {formError && (
              <p role="alert" className="text-sm text-red-600">
                {formError}
              </p>
            )}

            {isEditable && (
              <div className="flex justify-end">
                <Button type="submit" isLoading={saving}>
                  Guardar
                </Button>
              </div>
            )}
          </form>
        </CardBody>
      </Card>

      {order && (canSend || canCancel || canReceiveNow) && (
        <div className="flex justify-end gap-2">
          {canSend && (
            <Button type="button" onClick={() => void handleSend()} isLoading={sending}>
              Enviar
            </Button>
          )}
          {canReceiveNow && (
            <Button type="button" variant="secondary" onClick={handleReceive}>
              Recibir
            </Button>
          )}
          {canCancel && (
            <Button type="button" variant="danger" onClick={() => setConfirmCancel(true)}>
              Cancelar orden
            </Button>
          )}
        </div>
      )}

      {order && order.items.length > 0 && (
        <Card>
          <CardHeader
            title="Pedido vs. recibido"
            description="Calculado cruzando las recepciones vinculadas a esta orden — el backend no lo trae directo."
          />
          <CardBody>
            {progress.loading && <LoadingState label="Calculando progreso…" />}
            {!progress.loading && progress.error && (
              <ErrorState description="No se pudo calcular el progreso de recepción." />
            )}
            {!progress.loading && !progress.error && (
              <ul className="flex flex-col gap-2">
                {progress.rows.map((row) => (
                  <li
                    key={row.ingredient_id}
                    className="flex items-center justify-between rounded-md bg-gray-50 px-3 py-2 text-sm"
                  >
                    <span className="text-gray-900">{ingredientNameById.get(row.ingredient_id) ?? '—'}</span>
                    <span className="text-gray-600">
                      Pedido: {row.pedida} — Recibido: {row.recibida} — Pendiente: {row.pendiente}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      )}

      <ConfirmDialog
        open={confirmCancel}
        title="Cancelar orden de compra"
        description="¿Confirmas cancelar esta orden de compra? No se puede deshacer, y ya no se podrá enviar ni recibir contra ella."
        confirmLabel="Cancelar orden"
        tone="danger"
        isLoading={cancelling}
        onConfirm={handleConfirmCancel}
        onCancel={() => setConfirmCancel(false)}
      />
    </div>
  )
}
