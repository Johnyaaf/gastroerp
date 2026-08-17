import { useMemo, useState } from 'react'
import { useCatalog } from './CatalogContext'
import type { ProductResponse } from '@/api/types'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { LoadingState, ErrorState, EmptyState } from '@/components/ui/States'

interface CatalogPanelProps {
  onSelectProduct: (product: ProductResponse) => void
  disabled: boolean
}

/**
 * Zona catálogo del Detalle de Orden (§E.2): categorías + grid de productos
 * disponibles + buscador — mismo patrón de filtro/búsqueda que
 * `ProductosPage.tsx` del Módulo 01, adaptado a venta (solo productos
 * `activo && disponible`, sin acciones de edición).
 */
export function CatalogPanel({ onSelectProduct, disabled }: CatalogPanelProps) {
  const catalog = useCatalog()
  const [categoryId, setCategoryId] = useState<string | null>(null)
  const [search, setSearch] = useState('')

  const sellable = useMemo(
    () => catalog.products.filter((p) => p.activo && p.disponible),
    [catalog.products],
  )

  const categoriesWithProducts = useMemo(() => {
    const ids = new Set(sellable.map((p) => p.category_id))
    return catalog.categories.filter((c) => ids.has(c.id))
  }, [catalog.categories, sellable])

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase()
    return sellable.filter(
      (p) =>
        (!categoryId || p.category_id === categoryId) &&
        (!term || p.nombre.toLowerCase().includes(term) || p.sku.toLowerCase().includes(term)),
    )
  }, [sellable, categoryId, search])

  if (catalog.loading) return <LoadingState label="Cargando catálogo…" />

  if (catalog.error) {
    return (
      <ErrorState
        description="No se pudo cargar el catálogo de productos."
        action={
          <Button type="button" variant="secondary" onClick={catalog.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <Input
        label="Buscar producto"
        placeholder="Nombre o SKU…"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setCategoryId(null)}
          aria-pressed={categoryId === null}
          className={`rounded-full px-3 py-1.5 text-sm font-medium ${
            categoryId === null ? 'bg-brand-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Todas
        </button>
        {categoriesWithProducts.map((category) => (
          <button
            key={category.id}
            type="button"
            onClick={() => setCategoryId(category.id)}
            aria-pressed={categoryId === category.id}
            className={`rounded-full px-3 py-1.5 text-sm font-medium ${
              categoryId === category.id
                ? 'bg-brand-600 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            {category.nombre}
          </button>
        ))}
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title={
            sellable.length === 0
              ? 'No hay productos disponibles para vender'
              : 'Ningún producto coincide con la búsqueda'
          }
        />
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {filtered.map((product) => (
            <button
              key={product.id}
              type="button"
              disabled={disabled}
              onClick={() => onSelectProduct(product)}
              className="flex flex-col items-start gap-1 rounded-lg border border-gray-200 bg-white p-3 text-left shadow-sm transition-colors hover:border-brand-300 hover:bg-brand-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span className="text-sm font-medium text-gray-900">{product.nombre}</span>
              <span className="text-sm text-gray-600">${product.precio_venta}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
