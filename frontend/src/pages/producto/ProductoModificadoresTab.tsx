import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import { attachModifierGroup, detachModifierGroup, listModifierGroups, listProductModifierGroups } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Card, CardBody } from '@/components/ui/Card'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'
import { Button } from '@/components/ui/Button'

/**
 * Tab Modificadores (05_FRONTEND_MODULE_01_SPEC.md §2.8): NO crea grupos
 * acá — muestra los grupos ya existentes de la empresa como checkboxes para
 * asociarlos a este producto (a nivel de producto, no de variante — el
 * backend soporta asociación por variante pero no se expone en esta UI,
 * fuera de lo pedido). Si no hay ningún grupo creado todavía, un enlace
 * lleva a la pantalla dedicada "Modificadores".
 */
export function ProductoModificadoresTab({ productId }: { productId: string }) {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('products.manage')

  const groupsResource = useApiResource(() => listModifierGroups({ limit: 200 }), true)
  const groups = useMemo(() => groupsResource.data?.items ?? [], [groupsResource.data])

  const associationsResource = useApiResource(() => listProductModifierGroups(productId), true)
  const associations = useMemo(
    () => (associationsResource.data ?? []).filter((a) => a.product_variant_id === null),
    [associationsResource.data],
  )
  const associationByGroupId = useMemo(
    () => new Map(associations.map((a) => [a.modifier_group_id, a])),
    [associations],
  )

  const [pendingGroupId, setPendingGroupId] = useState<string | null>(null)

  async function handleToggle(groupId: string) {
    if (!canManage) return
    setPendingGroupId(groupId)
    try {
      const existing = associationByGroupId.get(groupId)
      if (existing) {
        await detachModifierGroup(productId, existing.id)
      } else {
        await attachModifierGroup(productId, groupId)
      }
      associationsResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo actualizar la asociación.'
      toast.error(message)
    } finally {
      setPendingGroupId(null)
    }
  }

  const loading = groupsResource.loading || associationsResource.loading
  const error = groupsResource.error || associationsResource.error

  if (loading) return <LoadingState label="Cargando modificadores…" />

  if (error) {
    return (
      <ErrorState
        description="No se pudieron cargar los grupos de modificadores."
        action={
          <Button
            variant="secondary"
            onClick={() => {
              groupsResource.reload()
              associationsResource.reload()
            }}
          >
            Reintentar
          </Button>
        }
      />
    )
  }

  if (groups.length === 0) {
    return (
      <EmptyState
        title="Todavía no hay grupos de modificadores en la empresa"
        description="Creá el primero en la pantalla dedicada de Modificadores."
        action={
          <Link
            to="/modificadores"
            className="inline-flex items-center justify-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700"
          >
            Ir a Modificadores
          </Link>
        }
      />
    )
  }

  return (
    <Card>
      <CardBody>
        <fieldset className="flex flex-col gap-3">
          <legend className="text-sm font-medium text-gray-700">
            Grupos de modificadores asociados a este producto
          </legend>
          {groups.map((group) => (
            <label key={group.id} className="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={associationByGroupId.has(group.id)}
                onChange={() => handleToggle(group.id)}
                disabled={!canManage || pendingGroupId === group.id}
                className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
              />
              {group.nombre}
              <span className="text-xs text-gray-400">
                ({group.tipo_seleccion === 'unica' ? 'selección única' : 'selección múltiple'})
              </span>
            </label>
          ))}
        </fieldset>
      </CardBody>
    </Card>
  )
}
