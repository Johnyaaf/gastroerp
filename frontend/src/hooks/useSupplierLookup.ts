import { useMemo } from 'react'
import { listSuppliers } from '@/api/resources'
import type { SupplierResponse } from '@/api/types'
import { useApiResource } from './useApiResource'

export interface SupplierLookup {
  suppliers: SupplierResponse[]
  supplierNameById: Map<string, string>
  loading: boolean
  error: 'forbidden' | 'failed' | null
}

/**
 * Mapa id→nombre de proveedores a partir de `GET /suppliers`
 * (13_FRONTEND_MODULE_05_SPEC.md §E, §M punto 2: ninguna respuesta de este
 * módulo resuelve `supplier_id` — confirmado con evidencia real de código,
 * no solo `ingredient_id`). Mismo patrón ya usado inline para ingredientes
 * en `ProductoRecetaTab`/`MovimientosInventarioPage`
 * (`useApiResource(() => listIngredients({limit:200}), true)` + `useMemo`),
 * factorizado acá en un hook reutilizable porque este bloque lo construye
 * sin consumidor real todavía — los Bloques 2 y 3 (Órdenes de Compra,
 * Recepciones) son quienes lo van a usar para mostrar el nombre del
 * proveedor en vez de su UUID crudo.
 */
export function useSupplierLookup(): SupplierLookup {
  const resource = useApiResource(() => listSuppliers({ limit: 200 }), true)
  const suppliers = useMemo(() => resource.data?.items ?? [], [resource.data])
  const supplierNameById = useMemo(
    () => new Map(suppliers.map((supplier) => [supplier.id, supplier.nombre])),
    [suppliers],
  )
  return { suppliers, supplierNameById, loading: resource.loading, error: resource.error }
}
