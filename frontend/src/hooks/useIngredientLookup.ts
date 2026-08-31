import { useMemo } from 'react'
import { listIngredients } from '@/api/resources'
import type { IngredientResponse } from '@/api/types'
import { useApiResource } from './useApiResource'

export interface IngredientLookup {
  ingredients: IngredientResponse[]
  ingredientNameById: Map<string, string>
  loading: boolean
  error: 'forbidden' | 'failed' | null
}

/**
 * Mapa id→nombre de ingredientes a partir de `GET /ingredients` — mismo
 * patrón exacto que `useSupplierLookup` (13_FRONTEND_MODULE_05_SPEC.md §E).
 * Reemplaza el patrón inline repetido (`useApiResource(() =>
 * listIngredients({limit:200}), true)` + `useMemo`) que existía disperso
 * en `ProductoRecetaTab`/`RecipeFormDrawer`/`MovimientosInventarioPage`
 * (Módulo 04) — refactorizados a este hook en el Bloque 2 del frontend de
 * Módulo 05 para que Órdenes de Compra (y los Bloques 2/3 en general)
 * consuman un único patrón consistente para ambos lookups, en vez de
 * duplicar el fetch otra vez.
 */
export function useIngredientLookup(): IngredientLookup {
  const resource = useApiResource(() => listIngredients({ limit: 200 }), true)
  const ingredients = useMemo(() => resource.data?.items ?? [], [resource.data])
  const ingredientNameById = useMemo(
    () => new Map(ingredients.map((ingredient) => [ingredient.id, ingredient.nombre])),
    [ingredients],
  )
  return { ingredients, ingredientNameById, loading: resource.loading, error: resource.error }
}
