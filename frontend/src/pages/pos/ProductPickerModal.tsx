import { useEffect, useState } from 'react'
import { useCatalog } from './CatalogContext'
import type { ModifierGroupResponse, ProductResponse } from '@/api/types'
import { Modal } from '@/components/ui/Modal'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'

export interface ProductSelection {
  productVariantId: string | null
  modifierIds: string[]
  comentario: string | null
}

interface ProductPickerModalProps {
  product: ProductResponse | null
  onClose: () => void
  onConfirm: (selection: ProductSelection) => void
  submitting: boolean
}

/**
 * Mini-selector inline (§E.2): a diferencia del CRUD de catálogo del
 * Módulo 01, acá es un paso rápido dentro de un flujo de venta, no una
 * página completa. Solo se abre para productos con variante y/o grupos de
 * modificadores — un producto simple se agrega directo (07_FRONTEND_MODULE_02_SPEC.md
 * §E.2), ver `OrdenPosPage.handleSelectProduct`.
 */
export function ProductPickerModal({ product, onClose, onConfirm, submitting }: ProductPickerModalProps) {
  const catalog = useCatalog()
  const variants = product ? catalog.getVariantsForProduct(product.id) : []
  const groups = product ? catalog.getModifierGroupsForProduct(product.id) : []

  const [variantId, setVariantId] = useState<string | null>(null)
  const [selectedModifiers, setSelectedModifiers] = useState<Record<string, string[]>>({})
  const [comentario, setComentario] = useState('')

  useEffect(() => {
    setVariantId(null)
    setSelectedModifiers({})
    setComentario('')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [product?.id])

  if (!product) return null

  function toggleModifier(group: ModifierGroupResponse, modifierId: string) {
    setSelectedModifiers((prev) => {
      const current = prev[group.id] ?? []
      if (group.tipo_seleccion === 'unica') {
        return { ...prev, [group.id]: current.includes(modifierId) ? [] : [modifierId] }
      }
      const next = current.includes(modifierId)
        ? current.filter((id) => id !== modifierId)
        : [...current, modifierId]
      return { ...prev, [group.id]: next }
    })
  }

  const variantRequired = variants.length > 0
  const variantValid = !variantRequired || variantId !== null
  const groupsValid = groups.every((group) => {
    const count = (selectedModifiers[group.id] ?? []).length
    return count >= group.min_selecciones && count <= group.max_selecciones
  })
  const canConfirm = variantValid && groupsValid && !submitting

  function handleConfirm() {
    if (!canConfirm) return
    onConfirm({
      productVariantId: variantId,
      modifierIds: Object.values(selectedModifiers).flat(),
      comentario: comentario.trim() || null,
    })
  }

  return (
    <Modal
      open={Boolean(product)}
      onClose={onClose}
      title={product.nombre}
      footer={
        <>
          <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
            Cancelar
          </Button>
          <Button type="button" onClick={handleConfirm} disabled={!canConfirm} isLoading={submitting}>
            Agregar
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {variantRequired && (
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-medium text-gray-700">Variante</legend>
            <div className="flex flex-wrap gap-2">
              {variants.map((variant) => (
                <button
                  key={variant.id}
                  type="button"
                  aria-pressed={variantId === variant.id}
                  onClick={() => setVariantId(variant.id)}
                  className={`rounded-md border px-3 py-1.5 text-sm font-medium ${
                    variantId === variant.id
                      ? 'border-brand-600 bg-brand-50 text-brand-700'
                      : 'border-gray-300 text-gray-700 hover:bg-gray-50'
                  }`}
                >
                  {variant.nombre}
                  {variant.precio_venta_override && (
                    <span className="ml-1 text-xs text-gray-500">${variant.precio_venta_override}</span>
                  )}
                </button>
              ))}
            </div>
          </fieldset>
        )}

        {groups.map((group) => (
          <fieldset key={group.id} className="flex flex-col gap-2">
            <legend className="text-sm font-medium text-gray-700">
              {group.nombre}
              {group.obligatorio && (
                <span className="ml-1 text-danger-600" aria-hidden="true">
                  *
                </span>
              )}
            </legend>
            <div className="flex flex-wrap gap-2">
              {catalog.getModifiersForGroup(group.id).map((modifier) => {
                const checked = (selectedModifiers[group.id] ?? []).includes(modifier.id)
                return (
                  <button
                    key={modifier.id}
                    type="button"
                    aria-pressed={checked}
                    onClick={() => toggleModifier(group, modifier.id)}
                    className={`rounded-md border px-3 py-1.5 text-sm font-medium ${
                      checked
                        ? 'border-brand-600 bg-brand-50 text-brand-700'
                        : 'border-gray-300 text-gray-700 hover:bg-gray-50'
                    }`}
                  >
                    {modifier.nombre}
                    {Number(modifier.precio_adicional) > 0 && (
                      <span className="ml-1 text-xs text-gray-500">+${modifier.precio_adicional}</span>
                    )}
                  </button>
                )
              })}
            </div>
          </fieldset>
        ))}

        <Input
          label="Comentario (opcional)"
          placeholder="Ej: sin sal"
          value={comentario}
          onChange={(event) => setComentario(event.target.value)}
        />
      </div>
    </Modal>
  )
}
