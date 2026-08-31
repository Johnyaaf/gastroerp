import { useLocation } from 'react-router-dom'
import { PageHeader } from '@/components/layout/PageHeader'

/**
 * Placeholder de ruta (13_FRONTEND_MODULE_05_SPEC.md §F.3 — Bloque 3,
 * TODAVÍA NO CONSTRUIDO). Existe únicamente para que el botón "Recibir" de
 * `OrdenCompraFormPage` (Bloque 2, §F.2) tenga una ruta real a la que
 * navegar, pasando la orden preseleccionada por `router state`
 * (`{ purchaseOrderId }`). La pantalla real de Recepciones (lista, alta
 * con/sin orden previa, devolución por línea) es responsabilidad exclusiva
 * del Bloque 3 — este archivo se reemplaza por completo ahí, no se
 * extiende.
 */
export function RecepcionesPage() {
  const location = useLocation()
  const state = location.state as { purchaseOrderId?: string } | null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recepciones"
        description="Esta pantalla todavía no está construida — llega en el Bloque 3 del frontend de Módulo 05."
      />
      <p className="text-sm text-gray-500">
        {state?.purchaseOrderId
          ? `Acá vas a poder recibir la orden de compra seleccionada (id ${state.purchaseOrderId}) cuando se construya esta pantalla.`
          : 'Registro de recepciones (con y sin orden de compra previa) y devolución a proveedor.'}
      </p>
    </div>
  )
}
