import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { getOrder } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { OrderItemStatusBadge, OrderServiceStatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState, EmptyState } from '@/components/ui/States'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import type { OrderItemState, OrderServiceState } from '@/lib/orderStates'

/**
 * Detalle de orden — versión MÍNIMA del Bloque 1
 * (07_FRONTEND_MODULE_02_SPEC.md, alcance explícito: "sin catálogo de
 * productos todavía, eso es el Bloque 2"). Solo lectura: confirma que la
 * apertura de mesa/mostrador navegó al recurso correcto y muestra los datos
 * ya reales que devuelve el backend. Sin CatalogLookup todavía (no
 * construido a propósito, ver informe) — los ítems se listan con su
 * `product_id` crudo, reemplazado por el nombre real en el Bloque 2.
 */
export function OrdenPosPage() {
  const { orderId } = useParams<{ orderId: string }>()
  const resource = useApiResource(() => getOrder(orderId!), Boolean(orderId), [orderId])

  if (resource.loading) return <LoadingState label="Cargando orden…" />

  if (resource.error) {
    return (
      <ErrorState
        description={
          resource.error === 'forbidden'
            ? 'No tenés permiso para ver esta orden.'
            : 'No se pudo cargar la orden.'
        }
        action={
          <Link to="/pos" className="text-sm font-medium text-brand-700 hover:underline">
            Volver a Mesas
          </Link>
        }
      />
    )
  }

  const order = resource.data
  if (!order) return null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={`Orden #${order.numero_diario}`}
        description={order.tipo === 'mesa' ? 'Mesa' : 'Mostrador'}
        action={
          <Link
            to="/pos"
            className="flex items-center gap-1.5 text-sm font-medium text-gray-600 hover:text-gray-900"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Volver a Mesas
          </Link>
        }
      />

      <Card>
        <CardHeader
          title="Estado"
          action={<OrderServiceStatusBadge estado={order.estado_servicio as OrderServiceState} />}
        />
        <CardBody>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-gray-500">Total</dt>
              <dd className="font-medium text-gray-900">${order.total}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Creada</dt>
              <dd className="font-medium text-gray-900">
                {new Date(order.created_at).toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' })}
              </dd>
            </div>
          </dl>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Ítems" description="Catálogo con nombres reales — Bloque 2." />
        <CardBody>
          {order.items.length === 0 ? (
            <EmptyState title="Esta orden todavía no tiene ítems" />
          ) : (
            <ul className="divide-y divide-gray-100">
              {order.items.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-4 py-2 text-sm">
                  <div>
                    <p className="font-medium text-gray-900">
                      {item.cantidad}× producto {item.product_id.slice(0, 8)}
                    </p>
                    {item.comentario && <p className="text-xs text-gray-500">{item.comentario}</p>}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-gray-600">${item.precio_unitario}</span>
                    <OrderItemStatusBadge estado={item.estado as OrderItemState} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </div>
  )
}
