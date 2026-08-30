import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { getProduct } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, ErrorState } from '@/components/ui/States'
import { Button } from '@/components/ui/Button'
import { ProductoGeneralTab } from './producto/ProductoGeneralTab'
import { ProductoVariantesTab } from './producto/ProductoVariantesTab'
import { ProductoModificadoresTab } from './producto/ProductoModificadoresTab'
import { ProductoRecetaTab } from './producto/ProductoRecetaTab'

type TabKey = 'general' | 'variantes' | 'modificadores' | 'receta'

const TABS: { key: TabKey; label: string }[] = [
  { key: 'general', label: 'General' },
  { key: 'variantes', label: 'Variantes' },
  { key: 'modificadores', label: 'Modificadores' },
  { key: 'receta', label: 'Receta' },
]

/**
 * Página de producto (05_FRONTEND_MODULE_01_SPEC.md §2.8): página completa,
 * no modal ni drawer — demasiada superficie para un modal, mejor
 * experiencia en tablet/teléfono con página dedicada y back button. Tabs
 * horizontales; Variantes/Modificadores/Receta solo tienen sentido con un
 * producto ya guardado (necesitan `product_id` real), así que quedan
 * deshabilitadas al crear uno nuevo hasta que General se guarda por primera
 * vez — sin wizard de pasos, un producto simple se crea sin pantallas
 * intermedias (§2.8). Cada tab carga sus propios datos solo al abrirse
 * (lazy, §10): no se monta ninguna hasta que el usuario la selecciona.
 *
 * Tab "Receta" (11_FRONTEND_MODULE_04_SPEC.md §E.3, Bloque 2 del frontend
 * de Módulo 04): activada — antes quedaba siempre deshabilitada con el
 * tooltip "Disponible cuando se implemente el Módulo de Recetas". Ahora
 * sigue exactamente la misma regla de habilitación que Variantes/
 * Modificadores (solo necesita `product`, sin condición especial propia).
 */
export function ProductoFormPage() {
  const { productId } = useParams<{ productId: string }>()
  const isNew = !productId
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState<TabKey>('general')

  const productResource = useApiResource(() => getProduct(productId!), !isNew, [productId])

  if (!isNew && productResource.loading) {
    return <LoadingState label="Cargando producto…" />
  }

  if (!isNew && productResource.error) {
    return (
      <ErrorState
        description="No se pudo cargar el producto."
        action={
          <Button variant="secondary" onClick={productResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  // No basta con `isNew` para saber si `product` ya está disponible: justo
  // después de crear, `onCreated` navega a la URL del producto nuevo antes
  // de que useApiResource termine de resolver el fetch — en ese instante
  // `isNew` ya es `false` pero `product` puede seguir siendo `null` por un
  // render. Todo lo que sigue se deriva de `product` directamente, nunca de
  // `isNew` a solas, para no asumir un valor no nulo que todavía no llegó.
  const product = productResource.data ?? null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={product ? product.nombre : 'Nuevo producto'}
        description={product ? `SKU ${product.sku}` : undefined}
      />

      <div className="border-b border-gray-200">
        <nav className="-mb-px flex gap-4" aria-label="Tabs">
          {TABS.map((tab) => {
            const disabled = !product && tab.key !== 'general'
            const title = disabled ? 'Guarda el producto primero' : undefined
            return (
              <button
                key={tab.key}
                type="button"
                disabled={disabled}
                title={title}
                onClick={() => setActiveTab(tab.key)}
                className={`border-b-2 px-1 py-3 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:text-gray-300 ${
                  activeTab === tab.key
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
                }`}
              >
                {tab.label}
              </button>
            )
          })}
        </nav>
      </div>

      {activeTab === 'general' && (
        <ProductoGeneralTab
          product={product}
          onCreated={(created) => navigate(`/productos/${created.id}`, { replace: true })}
          onSaved={() => productResource.reload()}
        />
      )}
      {activeTab === 'variantes' && product && <ProductoVariantesTab productId={product.id} />}
      {activeTab === 'modificadores' && product && <ProductoModificadoresTab productId={product.id} />}
      {activeTab === 'receta' && product && (
        <ProductoRecetaTab product={product} onProductUpdated={() => productResource.reload()} />
      )}
    </div>
  )
}
