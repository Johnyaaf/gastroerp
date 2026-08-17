import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  listCategories,
  listModifierGroups,
  listModifiers,
  listProductModifierGroups,
  listProducts,
  listProductVariants,
} from '@/api/resources'
import type {
  CategoryResponse,
  ModifierGroupResponse,
  ModifierResponse,
  ProductResponse,
  ProductVariantResponse,
} from '@/api/types'

const CATALOG_FETCH_LIMIT = 200

export interface CatalogLookup {
  loading: boolean
  error: 'failed' | null
  products: ProductResponse[]
  categories: CategoryResponse[]
  getProduct: (productId: string) => ProductResponse | undefined
  getProductName: (productId: string) => string
  getVariantName: (variantId: string) => string
  getModifierName: (modifierId: string) => string
  /** Variantes activas del producto (para el mini-selector, §J). */
  getVariantsForProduct: (productId: string) => ProductVariantResponse[]
  /** Grupos de modificadores asociados al producto a nivel de producto base
   * (`product_variant_id === null`) — mismo alcance ya establecido en
   * `ProductoModificadoresTab.tsx` del Módulo 01: el backend soporta
   * asociación por variante específica pero ninguna UI de este proyecto la
   * expone todavía. */
  getModifierGroupsForProduct: (productId: string) => ModifierGroupResponse[]
  getModifiersForGroup: (groupId: string) => ModifierResponse[]
  reload: () => void
}

const CatalogContext = createContext<CatalogLookup | null>(null)

/**
 * `CatalogLookup` (07_FRONTEND_MODULE_02_SPEC.md §J): mapas id→nombre de
 * productos/variantes/modificadores, construidos una vez al entrar al modo
 * POS desde los endpoints ya existentes del Módulo 01 — el backend de
 * órdenes no desnormaliza nombres (confirmado en la auditoría §15).
 *
 * Productos/categorías/grupos de modificadores son catálogos globales de la
 * empresa: una llamada cada uno. Variantes y asociaciones producto↔grupo NO
 * tienen endpoint bulk (solo `GET /products/{id}/variants` y
 * `GET /products/{id}/modifier-groups`, por producto) — se piden en paralelo
 * para todos los productos ya cargados. Con catálogos muy grandes esto es
 * N+1 solicitudes concurrentes; aceptable para el tamaño real de un
 * restaurante, documentado como límite conocido en el informe de entrega.
 */
export function CatalogProvider({ children }: { children: ReactNode }) {
  const [reloadToken, setReloadToken] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'failed' | null>(null)
  const [products, setProducts] = useState<ProductResponse[]>([])
  const [categories, setCategories] = useState<CategoryResponse[]>([])
  const [modifiersByGroupId, setModifiersByGroupId] = useState<Map<string, ModifierResponse[]>>(new Map())
  const [modifiersById, setModifiersById] = useState<Map<string, ModifierResponse>>(new Map())
  const [variantsById, setVariantsById] = useState<Map<string, ProductVariantResponse>>(new Map())
  const [variantsByProductId, setVariantsByProductId] = useState<Map<string, ProductVariantResponse[]>>(
    new Map(),
  )
  const [groupsByProductId, setGroupsByProductId] = useState<Map<string, ModifierGroupResponse[]>>(new Map())

  useEffect(() => {
    let cancelled = false

    async function load() {
      setLoading(true)
      setError(null)
      try {
        const [productsPage, categoriesPage, groupsPage] = await Promise.all([
          listProducts({ limit: CATALOG_FETCH_LIMIT }),
          listCategories({ limit: CATALOG_FETCH_LIMIT }),
          listModifierGroups({ limit: CATALOG_FETCH_LIMIT }),
        ])
        if (cancelled) return

        const [modifierPages, variantPages, associationLists] = await Promise.all([
          Promise.all(groupsPage.items.map((g) => listModifiers(g.id, { limit: CATALOG_FETCH_LIMIT }))),
          Promise.all(productsPage.items.map((p) => listProductVariants(p.id, { limit: CATALOG_FETCH_LIMIT }))),
          Promise.all(productsPage.items.map((p) => listProductModifierGroups(p.id))),
        ])
        if (cancelled) return

        const nextModifiersById = new Map<string, ModifierResponse>()
        const nextModifiersByGroupId = new Map<string, ModifierResponse[]>()
        groupsPage.items.forEach((group, idx) => {
          const items = modifierPages[idx]?.items ?? []
          nextModifiersByGroupId.set(group.id, items)
          items.forEach((m) => nextModifiersById.set(m.id, m))
        })

        const nextVariantsById = new Map<string, ProductVariantResponse>()
        const nextVariantsByProductId = new Map<string, ProductVariantResponse[]>()
        const groupsById = new Map(groupsPage.items.map((g) => [g.id, g]))
        const nextGroupsByProductId = new Map<string, ModifierGroupResponse[]>()
        productsPage.items.forEach((product, idx) => {
          const variants = variantPages[idx]?.items ?? []
          nextVariantsByProductId.set(product.id, variants)
          variants.forEach((v) => nextVariantsById.set(v.id, v))

          const productGroups = (associationLists[idx] ?? [])
            .filter((a) => a.product_variant_id === null)
            .map((a) => groupsById.get(a.modifier_group_id))
            .filter((g): g is ModifierGroupResponse => g !== undefined)
          nextGroupsByProductId.set(product.id, productGroups)
        })

        setProducts(productsPage.items)
        setCategories(categoriesPage.items)
        setModifiersById(nextModifiersById)
        setModifiersByGroupId(nextModifiersByGroupId)
        setVariantsById(nextVariantsById)
        setVariantsByProductId(nextVariantsByProductId)
        setGroupsByProductId(nextGroupsByProductId)
      } catch {
        if (!cancelled) setError('failed')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void load()
    return () => {
      cancelled = true
    }
  }, [reloadToken])

  const productsById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products])

  const value = useMemo<CatalogLookup>(
    () => ({
      loading,
      error,
      products,
      categories,
      getProduct: (id) => productsById.get(id),
      getProductName: (id) => productsById.get(id)?.nombre ?? 'Producto no disponible',
      getVariantName: (id) => variantsById.get(id)?.nombre ?? 'Variante no disponible',
      getModifierName: (id) => modifiersById.get(id)?.nombre ?? 'Modificador no disponible',
      getVariantsForProduct: (productId) =>
        (variantsByProductId.get(productId) ?? []).filter((v) => v.activo),
      getModifierGroupsForProduct: (productId) =>
        (groupsByProductId.get(productId) ?? []).filter((g) => g.activo),
      getModifiersForGroup: (groupId) =>
        (modifiersByGroupId.get(groupId) ?? []).filter((m) => m.activo),
      reload: () => setReloadToken((t) => t + 1),
    }),
    [
      loading,
      error,
      products,
      categories,
      productsById,
      variantsById,
      modifiersById,
      variantsByProductId,
      groupsByProductId,
      modifiersByGroupId,
    ],
  )

  return <CatalogContext.Provider value={value}>{children}</CatalogContext.Provider>
}

export function useCatalog(): CatalogLookup {
  const ctx = useContext(CatalogContext)
  if (!ctx) throw new Error('useCatalog debe usarse dentro de <CatalogProvider>')
  return ctx
}
