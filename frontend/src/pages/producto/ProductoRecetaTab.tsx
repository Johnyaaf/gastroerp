import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import { listIngredients, listRecipes, listUnitsOfMeasure, updateProduct } from '@/api/resources'
import type { ProductResponse, RecipeResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Card, CardBody } from '@/components/ui/Card'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'
import { RecipeFormDrawer } from '@/components/recipes/RecipeFormDrawer'

type RecipeDrawerState = { mode: 'create' } | { mode: 'edit'; recipe: RecipeResponse } | null

/**
 * Tab "Receta" de `ProductoFormPage` (11_FRONTEND_MODULE_04_SPEC.md §E.3,
 * Bloque 2) — activación real del tab que hasta ahora estaba deshabilitado
 * con tooltip "Disponible cuando se implemente el Módulo de Recetas".
 *
 * Dos permisos distintos gatean dos acciones distintas, a propósito
 * (coincide exactamente con el catálogo real del backend): `products.manage`
 * para activar `tiene_receta` (`PATCH /products/{id}`); `recipes.manage`
 * para crear/editar la receta en sí (`POST`/`PATCH /recipes`) — BODEGA
 * tiene el segundo pero no el primero.
 */
export function ProductoRecetaTab({
  product,
  onProductUpdated,
}: {
  product: ProductResponse
  onProductUpdated: () => void
}) {
  const toast = useToast()

  const recipeResource = useApiResource(
    () => listRecipes({ product_id: product.id, incluir_historial: false, limit: 1 }),
    true,
    [product.id],
  )
  const vigenteRecipe = recipeResource.data?.items[0] ?? null
  const hasVigenteRecipe = vigenteRecipe !== null

  const ingredientsResource = useApiResource(() => listIngredients({ limit: 200 }), true)
  const ingredientNameById = useMemo(
    () => new Map((ingredientsResource.data?.items ?? []).map((i) => [i.id, i.nombre])),
    [ingredientsResource.data],
  )
  const unitsResource = useApiResource(() => listUnitsOfMeasure({ limit: 200 }), true)
  const unitNameById = useMemo(
    () => new Map((unitsResource.data?.items ?? []).map((u) => [u.id, u.nombre])),
    [unitsResource.data],
  )

  const [confirmActivateWithoutRecipe, setConfirmActivateWithoutRecipe] = useState(false)
  const [activating, setActivating] = useState(false)
  const [recipeDrawer, setRecipeDrawer] = useState<RecipeDrawerState>(null)

  async function doActivate() {
    setActivating(true)
    try {
      await updateProduct(product.id, { tiene_receta: true })
      toast.success('Receta activada para este producto.')
      setConfirmActivateWithoutRecipe(false)
      onProductUpdated()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar la receta.'
      toast.error(message)
    } finally {
      setActivating(false)
    }
  }

  function handleActivateClick() {
    // Consecuencia directa del bloqueo 422 ya confirmado en send_to_kitchen
    // (10_MODULE_04_SPEC.md §D, retro-documentado): si no hay ninguna
    // receta vigente cargada todavía, activar tiene_receta=true deja al
    // producto invendible hasta cargar una — se advierte explícitamente
    // ANTES de activar, nunca en silencio.
    if (!hasVigenteRecipe) {
      setConfirmActivateWithoutRecipe(true)
      return
    }
    void doActivate()
  }

  function closeRecipeDrawer() {
    setRecipeDrawer(null)
  }

  function handleRecipeSaved() {
    setRecipeDrawer(null)
    recipeResource.reload()
  }

  if (recipeResource.loading) {
    return <LoadingState label="Cargando receta…" />
  }

  if (recipeResource.error) {
    return (
      <ErrorState
        description="No se pudo cargar la receta de este producto."
        action={
          <Button variant="secondary" onClick={recipeResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  if (!product.tiene_receta) {
    return (
      <>
        <Card>
          <CardBody>
            <EmptyState
              title="Este producto no tiene receta activada"
              description="Sin receta activa, el producto se vende sin descontar inventario — igual que hoy."
              action={
                <PermissionGuard permission="products.manage">
                  <Button type="button" onClick={handleActivateClick} isLoading={activating}>
                    Activar receta
                  </Button>
                </PermissionGuard>
              }
            />
          </CardBody>
        </Card>
        <ConfirmDialog
          open={confirmActivateWithoutRecipe}
          title="Activar receta sin ninguna versión cargada"
          description="Este producto no tiene ninguna receta cargada todavía. Si activas la receta ahora, el producto NO podrá venderse (el envío a comanda se rechaza) hasta que cargues una versión."
          confirmLabel="Activar de todos modos"
          tone="primary"
          isLoading={activating}
          onConfirm={doActivate}
          onCancel={() => setConfirmActivateWithoutRecipe(false)}
        />
      </>
    )
  }

  // tiene_receta = true, pero podría no haber ninguna versión cargada
  // todavía (activada por otra vía, ej. la pantalla standalone de Recetas
  // sin escribir nada, o justo después de un 422 que nunca se resolvió).
  if (!vigenteRecipe) {
    return (
      <>
        <Card>
          <CardBody>
            <EmptyState
              title="Receta activada, pero sin ninguna versión cargada"
              description="Este producto no podrá venderse hasta que cargues una receta (el envío a comanda se rechaza)."
              action={
                <PermissionGuard permission="recipes.manage">
                  <Button type="button" onClick={() => setRecipeDrawer({ mode: 'create' })}>
                    Cargar receta
                  </Button>
                </PermissionGuard>
              }
            />
          </CardBody>
        </Card>
        {recipeDrawer && (
          <RecipeFormDrawer
            mode="create"
            recipe={null}
            fixedProduct={{ id: product.id, label: product.nombre }}
            onClose={closeRecipeDrawer}
            onSaved={handleRecipeSaved}
          />
        )}
      </>
    )
  }

  return (
    <>
      <Card>
        <CardBody>
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-900">Versión vigente: v{vigenteRecipe.version}</p>
              <p className="text-sm text-gray-500">
                {vigenteRecipe.rendimiento_porciones} porción
                {vigenteRecipe.rendimiento_porciones === 1 ? '' : 'es'}
              </p>
            </div>
            <PermissionGuard permission="recipes.manage">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setRecipeDrawer({ mode: 'edit', recipe: vigenteRecipe })}
              >
                Editar receta
              </Button>
            </PermissionGuard>
          </div>

          <ul className="mt-4 flex flex-col gap-2">
            {vigenteRecipe.items.map((item) => (
              <li key={item.id} className="flex items-center justify-between rounded-md bg-gray-50 px-3 py-2 text-sm">
                <span className="text-gray-900">
                  {ingredientNameById.get(item.ingredient_id) ?? '—'}
                  {item.es_opcional && <span className="ml-1 text-gray-500">(opcional)</span>}
                </span>
                <span className="text-gray-600">
                  {item.cantidad} {unitNameById.get(item.unit_of_measure_id) ?? '—'}
                  {Number(item.merma_pct) > 0 && ` · merma ${item.merma_pct}`}
                </span>
              </li>
            ))}
          </ul>
        </CardBody>
      </Card>

      {recipeDrawer && (
        <RecipeFormDrawer
          mode={recipeDrawer.mode}
          recipe={recipeDrawer.mode === 'edit' ? recipeDrawer.recipe : null}
          fixedProduct={{ id: product.id, label: product.nombre }}
          onClose={closeRecipeDrawer}
          onSaved={handleRecipeSaved}
        />
      )}
    </>
  )
}
