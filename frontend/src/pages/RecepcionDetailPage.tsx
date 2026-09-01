import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import { getPurchase, returnReceiptItem } from '@/api/resources'
import type { PurchaseReceiptItemResponse } from '@/api/types'
import { useActiveLocation } from '@/location/LocationContext'
import { useSupplierLookup } from '@/hooks/useSupplierLookup'
import { useIngredientLookup } from '@/hooks/useIngredientLookup'
import { useApiResource } from '@/hooks/useApiResource'
import { formatDate } from '@/lib/datetime'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { Modal } from '@/components/ui/Modal'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, ErrorState } from '@/components/ui/States'

/**
 * Detalle de Recepción (12_MODULE_05_SPEC.md v1.2 §D, §F.3-4, §H;
 * 13_FRONTEND_MODULE_05_SPEC.md §F.3, Bloque 3): lista de
 * `purchase_receipt_items` con `cantidad_recibida`/`costo_unitario_real`/
 * `cantidad_devuelta` acumulada. Acción "Devolver" solo aparece —no
 * "deshabilitada", AUSENTE— con `purchases.return` (permiso separado, no
 * agrupado con `.manage`, §G) y solo en líneas con saldo neto disponible
 * (`cantidad_recibida - cantidad_devuelta > 0`).
 *
 * El motivo de la devolución es texto libre, NO el catálogo de
 * `cancellation_reasons` (§F.4 del backend, ya cerrado). El 422 por
 * exceder el saldo disponible se muestra tal cual llega del backend
 * (§H: "mostrar el saldo disponible real") — el mensaje real ya incluye
 * el número exacto, no se recalcula en el cliente.
 */
export function RecepcionDetailPage() {
  const { purchaseId } = useParams<{ purchaseId: string }>()
  const toast = useToast()
  const { hasPermission } = useAuth()
  const canReturn = hasPermission('purchases.return')

  const { locations } = useActiveLocation()
  const locationNameById = new Map(locations.map((location) => [location.id, location.nombre]))
  const { supplierNameById } = useSupplierLookup()
  const { ingredientNameById } = useIngredientLookup()

  const purchaseResource = useApiResource(() => getPurchase(purchaseId!), Boolean(purchaseId), [purchaseId])
  const purchase = purchaseResource.data ?? null

  const [returnTarget, setReturnTarget] = useState<PurchaseReceiptItemResponse | null>(null)
  const [cantidad, setCantidad] = useState('')
  const [motivo, setMotivo] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [returning, setReturning] = useState(false)

  function openReturn(item: PurchaseReceiptItemResponse) {
    setReturnTarget(item)
    setCantidad('')
    setMotivo('')
    setFieldError(null)
  }

  function closeReturn() {
    if (returning) return
    setReturnTarget(null)
  }

  async function handleConfirmReturn(event: FormEvent) {
    event.preventDefault()
    if (!returnTarget || !purchase) return
    setFieldError(null)

    const cantidadNumber = Number(cantidad)
    if (!cantidad.trim() || !Number.isFinite(cantidadNumber) || cantidadNumber <= 0) {
      setFieldError('La cantidad a devolver debe ser mayor a 0')
      return
    }
    if (!motivo.trim()) {
      setFieldError('El motivo es obligatorio')
      return
    }

    setReturning(true)
    try {
      await returnReceiptItem(purchase.id, returnTarget.id, {
        cantidad_devuelta: cantidad.trim(),
        motivo: motivo.trim(),
      })
      toast.success('Devolución registrada correctamente.')
      setReturnTarget(null)
      purchaseResource.reload()
    } catch (err) {
      setFieldError(
        err instanceof ApiError
          ? err.message || 'No se pudo registrar la devolución.'
          : 'No se pudo conectar con el servidor. Intenta nuevamente.',
      )
    } finally {
      setReturning(false)
    }
  }

  if (purchaseResource.loading) {
    return <LoadingState label="Cargando recepción…" />
  }

  if (purchaseResource.error || !purchase) {
    return (
      <ErrorState
        description="No se pudo cargar la recepción."
        action={
          <Button variant="secondary" onClick={purchaseResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  const columns: Column<PurchaseReceiptItemResponse>[] = [
    {
      key: 'ingrediente',
      header: 'Ingrediente',
      render: (row) => ingredientNameById.get(row.ingredient_id) ?? '—',
    },
    { key: 'cantidad_recibida', header: 'Cantidad recibida', render: (row) => row.cantidad_recibida },
    { key: 'costo_unitario_real', header: 'Costo unitario real', render: (row) => row.costo_unitario_real },
    { key: 'cantidad_devuelta', header: 'Cantidad devuelta', render: (row) => row.cantidad_devuelta },
  ]

  if (canReturn) {
    columns.push({
      key: 'acciones',
      header: 'Acciones',
      className: 'text-right',
      render: (row) => {
        const disponible = Number(row.cantidad_recibida) - Number(row.cantidad_devuelta)
        if (disponible <= 0) return null
        return (
          <div className="flex justify-end">
            <Button type="button" variant="ghost" size="sm" onClick={() => openReturn(row)}>
              Devolver
            </Button>
          </div>
        )
      },
    })
  }

  const returnTargetDisponible = returnTarget
    ? Number(returnTarget.cantidad_recibida) - Number(returnTarget.cantidad_devuelta)
    : 0

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recepción"
        description={`${supplierNameById.get(purchase.supplier_id) ?? '—'} · ${locationNameById.get(purchase.location_id) ?? '—'} · ${formatDate(purchase.fecha)}`}
      />

      <Card>
        <CardBody className="flex flex-col gap-2 text-sm text-gray-700">
          <div>
            <span className="font-medium">N° de documento:</span> {purchase.numero_documento ?? '—'}
          </div>
          <div>
            <span className="font-medium">Orden de compra:</span>{' '}
            {purchase.purchase_order_id ? (
              <Link
                to={`/ordenes-compra/${purchase.purchase_order_id}`}
                className="text-brand-700 hover:underline"
              >
                Ver orden
              </Link>
            ) : (
              'Sin orden'
            )}
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Ítems recibidos" />
        <CardBody>
          <DataTable columns={columns} rows={purchase.items} getRowKey={(row) => row.id} />
        </CardBody>
      </Card>

      <Modal
        open={returnTarget !== null}
        onClose={closeReturn}
        title="Devolver a proveedor"
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeReturn} disabled={returning}>
              Cancelar
            </Button>
            <Button type="submit" form="return-form" variant="danger" isLoading={returning}>
              Confirmar devolución
            </Button>
          </>
        }
      >
        {returnTarget && (
          <form id="return-form" onSubmit={handleConfirmReturn} noValidate className="flex flex-col gap-4">
            <p className="text-sm text-gray-600">
              {ingredientNameById.get(returnTarget.ingredient_id) ?? '—'} — disponible neto: {returnTargetDisponible}
            </p>
            <Input
              label="Cantidad a devolver"
              type="number"
              step="0.0001"
              min={0}
              value={cantidad}
              onChange={(event) => setCantidad(event.target.value)}
              disabled={returning}
            />
            <Input
              label="Motivo"
              value={motivo}
              onChange={(event) => setMotivo(event.target.value)}
              disabled={returning}
              hint="Texto libre — ej. «Llegó dañado», «No es lo pedido»."
            />
            {fieldError && (
              <p role="alert" className="text-sm text-red-600">
                {fieldError}
              </p>
            )}
          </form>
        )}
      </Modal>
    </div>
  )
}
