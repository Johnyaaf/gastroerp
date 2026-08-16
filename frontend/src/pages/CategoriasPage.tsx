import { useMemo, useState, type FormEvent } from 'react'
import { ChevronDown, ChevronRight, Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import { activateCategory, createCategory, deactivateCategory, listCategories, updateCategory } from '@/api/resources'
import type { CategoryResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { buildCategoryTreeRows } from '@/lib/categoryTree'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { Modal } from '@/components/ui/Modal'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

const FETCH_ALL_LIMIT = 200

interface FormState {
  nombre: string
  parent_id: string
  orden: string
}

function toFormState(category: CategoryResponse): FormState {
  return { nombre: category.nombre, parent_id: category.parent_id ?? '', orden: String(category.orden) }
}

type DrawerState =
  | { mode: 'create'; parentId: string | null }
  | { mode: 'edit'; category: CategoryResponse }
  | null

/**
 * Pantalla Categorías (05_FRONTEND_MODULE_01_SPEC.md §2.7): tabla plana con
 * indentación (alternativa explícitamente válida al árbol interactivo,
 * "prioriza la que Codex pueda entregar de forma más robusta") con
 * expandir/colapsar real por nodo, "+" para subcategoría, orden editable
 * inline.
 *
 * El error de desactivar con subcategorías/productos activos se muestra en
 * un modal legible con el mensaje específico del backend — SIN listado de
 * afectados: verificado contra application/categories/use_cases.py que el
 * 422 real es un string plano, no una lista de IDs/nombres (decisión
 * confirmada explícitamente: no se inventa esa lista, ni se cambia el
 * backend en este incremento).
 */
export function CategoriasPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('categories.manage')

  const categoriesResource = useApiResource(() => listCategories({ limit: FETCH_ALL_LIMIT, offset: 0 }), true)
  const categories = useMemo(() => categoriesResource.data?.items ?? [], [categoriesResource.data])

  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(new Set())
  const rows = useMemo(() => buildCategoryTreeRows(categories, collapsedIds), [categories, collapsedIds])

  function toggleCollapsed(id: string) {
    setCollapsedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const [drawerState, setDrawerState] = useState<DrawerState>(null)
  const [form, setForm] = useState<FormState>({ nombre: '', parent_id: '', orden: '0' })
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [confirmTarget, setConfirmTarget] = useState<CategoryResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)
  const [blockedMessage, setBlockedMessage] = useState<{ category: CategoryResponse; message: string } | null>(
    null,
  )

  function openCreate(parentId: string | null) {
    setForm({ nombre: '', parent_id: parentId ?? '', orden: '0' })
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'create', parentId })
  }

  function openEdit(category: CategoryResponse) {
    setForm(toFormState(category))
    setNombreError(undefined)
    setDrawerError(null)
    setDrawerState({ mode: 'edit', category })
  }

  function closeDrawer() {
    if (saving) return
    setDrawerState(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    if (!form.nombre.trim()) {
      setNombreError('El nombre es obligatorio')
      return
    }
    setNombreError(undefined)

    const orden = Number(form.orden)
    setSaving(true)
    try {
      const payload = {
        nombre: form.nombre.trim(),
        parent_id: form.parent_id || null,
        orden: Number.isFinite(orden) ? orden : 0,
      }
      if (drawerState?.mode === 'edit') {
        await updateCategory(drawerState.category.id, payload)
        toast.success('Categoría actualizada correctamente.')
      } else {
        await createCategory(payload)
        toast.success('Categoría creada correctamente.')
      }
      setDrawerState(null)
      categoriesResource.reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('nombre')) setNombreError(message)
        else setDrawerError(message)
      } else {
        setDrawerError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmDeactivate() {
    if (!confirmTarget) return
    setDeactivating(true)
    try {
      await deactivateCategory(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivada.`)
      setConfirmTarget(null)
      categoriesResource.reload()
    } catch (err) {
      setConfirmTarget(null)
      if (err instanceof ApiError) {
        // Mensaje específico del backend en un modal legible, no un toast
        // genérico (05_FRONTEND_MODULE_01_SPEC.md §2.7).
        setBlockedMessage({ category: confirmTarget, message: err.message })
      } else {
        toast.error('No se pudo desactivar la categoría.')
      }
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(category: CategoryResponse) {
    try {
      await activateCategory(category.id)
      toast.success(`"${category.nombre}" fue activada.`)
      categoriesResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar la categoría.'
      toast.error(message)
    }
  }

  async function handleOrdenBlur(category: CategoryResponse, rawValue: string) {
    const nextOrden = Number(rawValue)
    if (!Number.isFinite(nextOrden) || nextOrden === category.orden) return
    try {
      await updateCategory(category.id, { orden: nextOrden })
      categoriesResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo actualizar el orden.'
      toast.error(message)
      categoriesResource.reload()
    }
  }

  const parentOptions = (excludeId?: string) =>
    categories
      .filter((c) => c.id !== excludeId)
      .map((c) => ({ value: c.id, label: c.nombre }))

  if (categoriesResource.loading) {
    return <LoadingState label="Cargando categorías…" />
  }

  if (categoriesResource.error) {
    return (
      <ErrorState
        description="No se pudieron cargar las categorías."
        action={
          <Button variant="secondary" onClick={categoriesResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Categorías"
        description="Jerarquía del catálogo de productos."
        action={
          <PermissionGuard permission="categories.manage">
            <Button type="button" onClick={() => openCreate(null)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nueva categoría
            </Button>
          </PermissionGuard>
        }
      />

      {categories.length === 0 && (
        <EmptyState
          title="Todavía no hay categorías configuradas"
          description="Crea la primera para empezar a organizar tu catálogo."
          action={
            <PermissionGuard permission="categories.manage">
              <Button type="button" onClick={() => openCreate(null)}>
                Crear la primera
              </Button>
            </PermissionGuard>
          }
        />
      )}

      {categories.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th scope="col" className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Nombre
                </th>
                <th scope="col" className="w-24 px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Orden
                </th>
                <th scope="col" className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Estado
                </th>
                {canManage && (
                  <th scope="col" className="px-4 py-2.5 text-right text-xs font-semibold uppercase tracking-wide text-gray-500">
                    Acciones
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {rows.map(({ category, depth, hasChildren }) => (
                <tr key={category.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2.5 text-sm text-gray-700">
                    <div className="flex items-center gap-1" style={{ paddingLeft: depth * 20 }}>
                      {hasChildren ? (
                        <button
                          type="button"
                          onClick={() => toggleCollapsed(category.id)}
                          aria-label={collapsedIds.has(category.id) ? 'Expandir' : 'Colapsar'}
                          className="rounded p-0.5 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
                        >
                          {collapsedIds.has(category.id) ? (
                            <ChevronRight className="h-4 w-4" aria-hidden="true" />
                          ) : (
                            <ChevronDown className="h-4 w-4" aria-hidden="true" />
                          )}
                        </button>
                      ) : (
                        <span className="w-5" aria-hidden="true" />
                      )}
                      {category.nombre}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-sm text-gray-700">
                    {canManage ? (
                      <input
                        type="number"
                        defaultValue={category.orden}
                        aria-label={`Orden de ${category.nombre}`}
                        onBlur={(event) => handleOrdenBlur(category, event.target.value)}
                        className="w-16 rounded-md border border-gray-300 px-2 py-1 text-sm"
                      />
                    ) : (
                      category.orden
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-sm text-gray-700">
                    <StatusBadge value={category.activo} />
                  </td>
                  {canManage && (
                    <td className="px-4 py-2.5 text-right text-sm text-gray-700">
                      <div className="flex justify-end gap-2">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => openCreate(category.id)}
                          aria-label={`Agregar subcategoría de ${category.nombre}`}
                        >
                          <Plus className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button type="button" variant="ghost" size="sm" onClick={() => openEdit(category)}>
                          Editar
                        </Button>
                        {category.activo ? (
                          <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmTarget(category)}>
                            Desactivar
                          </Button>
                        ) : (
                          <Button type="button" variant="ghost" size="sm" onClick={() => handleActivate(category)}>
                            Activar
                          </Button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Drawer
        open={drawerState !== null}
        onClose={closeDrawer}
        title={
          drawerState?.mode === 'edit'
            ? 'Editar categoría'
            : drawerState?.parentId
              ? 'Nueva subcategoría'
              : 'Nueva categoría'
        }
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeDrawer} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="categorias-drawer-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="categorias-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
            disabled={saving}
            required
          />
          <Select
            label="Categoría padre"
            value={form.parent_id}
            onChange={(event) => setForm({ ...form, parent_id: event.target.value })}
            disabled={saving}
            options={[
              { value: '', label: 'Sin categoría padre' },
              ...parentOptions(drawerState?.mode === 'edit' ? drawerState.category.id : undefined),
            ]}
          />
          <Input
            label="Orden de despliegue"
            type="number"
            value={form.orden}
            onChange={(event) => setForm({ ...form, orden: event.target.value })}
            disabled={saving}
          />
          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>

      <ConfirmDialog
        open={confirmTarget !== null}
        title="Desactivar categoría"
        description={
          confirmTarget ? `¿Confirmas desactivar "${confirmTarget.nombre}"?` : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmTarget(null)}
      />

      <Modal
        open={blockedMessage !== null}
        onClose={() => setBlockedMessage(null)}
        title="No se puede desactivar esta categoría"
        footer={
          <Button type="button" onClick={() => setBlockedMessage(null)}>
            Entendido
          </Button>
        }
      >
        <p className="text-sm text-gray-700">{blockedMessage?.message}</p>
      </Modal>
    </div>
  )
}
