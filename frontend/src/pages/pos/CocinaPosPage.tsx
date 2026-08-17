import { useCallback, useEffect, useState } from 'react'
import { useActiveLocation } from '@/location/LocationContext'
import { ApiError } from '@/api/client'
import { getOrder, listOrders, updateKitchenStatus } from '@/api/resources'
import type { OrderDetailResponse, OrderItemResponse } from '@/api/types'
import { useInterval } from '@/hooks/useInterval'
import { useToast } from '@/components/ui/Toast'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState, EmptyState } from '@/components/ui/States'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { useCatalog } from './CatalogContext'

const POLL_MS = 4000

interface KitchenGroup {
  order: OrderDetailResponse
  items: OrderItemResponse[]
}

/**
 * Vista de Cocina mínima (07_FRONTEND_MODULE_02_SPEC.md §E.3, decisión D1):
 * solo las dos transiciones de preparación ya construidas en backend, sin
 * estaciones, tiempos ni alertas de un futuro KDS. Entrega (`listo ->
 * entregado`) NO vive acá — es acción del garzón en el panel de orden
 * (decisión F: cocina nunca entrega).
 *
 * Cualquier `order_item` en `recibido`/`en_preparacion` pertenece siempre
 * a una orden con `estado_servicio = en_preparacion` — invariante real del
 * backend (`_advance_order_to_en_preparacion_if_needed` dispara esa
 * transición en el mismo `send_to_kitchen` que crea el primer `recibido`,
 * y `servida` exige cero ítems no terminales). Por eso una sola llamada a
 * `GET /orders?estado=en_preparacion` alcanza para encontrar las órdenes
 * relevantes — el filtro `estado=abierta` que la spec dejaba como posible
 * nunca puede aportar ítems a esta vista.
 *
 * `GET /orders` (listado) no trae `items[]` (§H) y no existe un endpoint
 * bulk de ítems — se pide el detalle completo de cada orden encontrada
 * (`GET /orders/{id}`) en paralelo. Con muchas órdenes simultáneas en
 * preparación esto es N+1 solicitudes por ciclo de polling (cada 4s);
 * aceptable para el tamaño real de un turno de restaurante, mismo límite
 * ya documentado para `CatalogContext` en el Bloque 2.
 *
 * Variante y modificadores de cada ítem se muestran aunque el texto de la
 * spec solo menciona "nombre resuelto, cantidad, comentario" — omitirlos
 * dejaría a cocina sin saber, por ejemplo, que una hamburguesa es "sin
 * cebolla" o de la variante "Grande"; el dato ya está disponible vía
 * `CatalogLookup`, mostrarlo es un agregado mecánico, no una decisión de
 * negocio nueva (ver informe de entrega).
 */
export function CocinaPosPage() {
  const { selectedLocationId } = useActiveLocation()
  const toast = useToast()
  const catalog = useCatalog()

  const [groups, setGroups] = useState<KitchenGroup[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'forbidden' | 'failed' | null>(null)
  const [processingItemId, setProcessingItemId] = useState<string | null>(null)

  const fetchAll = useCallback(async () => {
    if (!selectedLocationId) return
    try {
      const ordersPage = await listOrders({
        location_id: selectedLocationId,
        estado: 'en_preparacion',
        limit: 200,
      })
      const details = await Promise.all(ordersPage.items.map((o) => getOrder(o.id)))
      const nextGroups = details
        .map((order) => ({
          order,
          items: order.items.filter((item) => item.estado === 'recibido' || item.estado === 'en_preparacion'),
        }))
        .filter((group) => group.items.length > 0)
        .sort((a, b) => a.order.numero_diario - b.order.numero_diario)
      setGroups(nextGroups)
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 403 ? 'forbidden' : 'failed')
    } finally {
      setLoading(false)
    }
  }, [selectedLocationId])

  useEffect(() => {
    setLoading(true)
    void fetchAll()
  }, [fetchAll])

  useInterval(fetchAll, selectedLocationId ? POLL_MS : null)

  async function handleAdvance(order: OrderDetailResponse, item: OrderItemResponse) {
    if (processingItemId) return
    const target = item.estado === 'recibido' ? 'en_preparacion' : 'listo'
    setProcessingItemId(item.id)
    try {
      await updateKitchenStatus(order.id, item.id, target)
      await fetchAll()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'No se pudo actualizar el ítem.')
    } finally {
      setProcessingItemId(null)
    }
  }

  if (!selectedLocationId) {
    return (
      <EmptyState
        title="No tenés un local asignado"
        description="Pedile a un administrador que te asigne al menos un local para poder operar cocina."
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Cocina" description="Ítems en preparación, agrupados por orden." />

      {loading && groups.length === 0 && <LoadingState label="Cargando cocina…" />}

      {!loading && error && (
        <ErrorState
          description={
            error === 'forbidden'
              ? 'No tenés permiso para ver las órdenes de este local.'
              : 'No se pudieron cargar los ítems de cocina.'
          }
          action={
            <Button type="button" variant="secondary" onClick={() => void fetchAll()}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && groups.length === 0 && (
        <EmptyState title="No hay ítems pendientes de preparación" />
      )}

      {!loading && !error && groups.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((group) => (
            <Card key={group.order.id}>
              <CardHeader
                title={`Orden #${group.order.numero_diario}`}
                description={group.order.tipo === 'mesa' ? 'Mesa' : 'Mostrador'}
              />
              <CardBody>
                <ul className="flex flex-col divide-y divide-gray-100">
                  {group.items.map((item) => (
                    <KitchenItemRow
                      key={item.id}
                      item={item}
                      processing={processingItemId === item.id}
                      onAdvance={() => void handleAdvance(group.order, item)}
                      productName={catalog.getProductName(item.product_id)}
                      variantName={item.product_variant_id ? catalog.getVariantName(item.product_variant_id) : null}
                      modifierNames={item.modifiers.map((m) => catalog.getModifierName(m.modifier_id))}
                    />
                  ))}
                </ul>
              </CardBody>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

function KitchenItemRow({
  item,
  processing,
  onAdvance,
  productName,
  variantName,
  modifierNames,
}: {
  item: OrderItemResponse
  processing: boolean
  onAdvance: () => void
  productName: string
  variantName: string | null
  modifierNames: string[]
}) {
  const label = item.estado === 'recibido' ? 'Iniciar preparación' : 'Marcar listo'

  return (
    <li className="flex flex-col gap-2 py-3 text-sm">
      <div>
        <p className="font-medium text-gray-900">
          {item.cantidad}× {productName}
          {variantName && <span className="text-gray-500"> · {variantName}</span>}
        </p>
        {modifierNames.length > 0 && <p className="text-xs text-gray-500">{modifierNames.join(', ')}</p>}
        {item.comentario && <p className="text-xs italic text-gray-500">"{item.comentario}"</p>}
      </div>
      <Button type="button" size="md" className="w-full" onClick={onAdvance} isLoading={processing}>
        {label}
      </Button>
    </li>
  )
}
