import { useState, type FormEvent } from 'react'
import { ChevronDown, ChevronRight, Plus } from 'lucide-react'
import { useAuth } from '@/auth/AuthContext'
import { PermissionGuard } from '@/auth/PermissionGuard'
import { ApiError } from '@/api/client'
import {
  activateModifier,
  activateModifierGroup,
  createModifier,
  createModifierGroup,
  deactivateModifier,
  deactivateModifierGroup,
  listModifierGroups,
  listModifiers,
  updateModifierGroup,
} from '@/api/resources'
import type { ModifierGroupResponse, ModifierResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { StatusBadge } from '@/components/ui/Badge'
import { PageHeader } from '@/components/layout/PageHeader'
import { Modal } from '@/components/ui/Modal'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

interface GroupFormState {
  nombre: string
  tipo_seleccion: string
  obligatorio: boolean
  min_selecciones: string
  max_selecciones: string
}

const EMPTY_GROUP_FORM: GroupFormState = {
  nombre: '',
  tipo_seleccion: 'multiple',
  obligatorio: false,
  min_selecciones: '0',
  max_selecciones: '1',
}

function toGroupFormState(group: ModifierGroupResponse): GroupFormState {
  return {
    nombre: group.nombre,
    tipo_seleccion: group.tipo_seleccion,
    obligatorio: group.obligatorio,
    min_selecciones: String(group.min_selecciones),
    max_selecciones: String(group.max_selecciones),
  }
}

type ModalState = { mode: 'create' } | { mode: 'edit'; group: ModifierGroupResponse } | null

/**
 * Pantalla Modificadores (05_FRONTEND_MODULE_01_SPEC.md §2.9): lista de
 * grupos con expansión por grupo para ver/editar sus modificadores.
 * Creación/edición de grupo en Modal (entidad pequeña y autocontenida, no
 * drawer ni página). El campo "ingrediente asociado" del modificador queda
 * completamente omitido (no solo deshabilitado): no existe ningún endpoint
 * de `ingredients` en el backend todavía (verificado), así que no hay nada
 * que listar en un selector — mostrar uno vacío sería más confuso que útil.
 */
export function ModificadoresPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canManage = hasPermission('modifier_groups.manage')

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listModifierGroups,
    { enabled: true },
  )

  const [expandedId, setExpandedId] = useState<string | null>(null)

  const [modalState, setModalState] = useState<ModalState>(null)
  const [form, setForm] = useState<GroupFormState>(EMPTY_GROUP_FORM)
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [modalError, setModalError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [confirmTarget, setConfirmTarget] = useState<ModifierGroupResponse | null>(null)
  const [deactivating, setDeactivating] = useState(false)

  function openCreate() {
    setForm(EMPTY_GROUP_FORM)
    setNombreError(undefined)
    setModalError(null)
    setModalState({ mode: 'create' })
  }

  function openEdit(group: ModifierGroupResponse) {
    setForm(toGroupFormState(group))
    setNombreError(undefined)
    setModalError(null)
    setModalState({ mode: 'edit', group })
  }

  function closeModal() {
    if (saving) return
    setModalState(null)
  }

  function handleTipoSeleccionChange(value: string) {
    setForm((prev) => ({
      ...prev,
      tipo_seleccion: value,
      max_selecciones: value === 'unica' ? '1' : prev.max_selecciones,
    }))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setModalError(null)

    if (!form.nombre.trim()) {
      setNombreError('El nombre es obligatorio')
      return
    }
    setNombreError(undefined)

    setSaving(true)
    try {
      const payload = {
        nombre: form.nombre.trim(),
        tipo_seleccion: form.tipo_seleccion,
        obligatorio: form.obligatorio,
        min_selecciones: Number(form.min_selecciones) || 0,
        max_selecciones: Number(form.max_selecciones) || 1,
      }
      if (modalState?.mode === 'edit') {
        await updateModifierGroup(modalState.group.id, payload)
        toast.success('Grupo actualizado correctamente.')
      } else {
        await createModifierGroup(payload)
        toast.success('Grupo creado correctamente.')
      }
      setModalState(null)
      reload()
    } catch (err) {
      if (err instanceof ApiError) {
        const message = err.message || 'No se pudo guardar. Intenta nuevamente.'
        if (message.toLowerCase().includes('nombre')) setNombreError(message)
        else setModalError(message)
      } else {
        setModalError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmDeactivate() {
    if (!confirmTarget) return
    setDeactivating(true)
    try {
      await deactivateModifierGroup(confirmTarget.id)
      toast.success(`"${confirmTarget.nombre}" fue desactivado.`)
      setConfirmTarget(null)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo desactivar el grupo.'
      toast.error(message)
    } finally {
      setDeactivating(false)
    }
  }

  async function handleActivate(group: ModifierGroupResponse) {
    try {
      await activateModifierGroup(group.id)
      toast.success(`"${group.nombre}" fue activado.`)
      reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo activar el grupo.'
      toast.error(message)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Modificadores"
        description="Grupos de modificadores reutilizables entre productos."
        action={
          <PermissionGuard permission="modifier_groups.manage">
            <Button type="button" onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Nuevo grupo
            </Button>
          </PermissionGuard>
        }
      />

      {loading && items.length === 0 && <LoadingState label="Cargando grupos de modificadores…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los grupos de modificadores."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay grupos de modificadores"
          description="Crea el primero para poder asociarlo a tus productos."
          action={
            <PermissionGuard permission="modifier_groups.manage">
              <Button type="button" onClick={openCreate}>
                Crear el primero
              </Button>
            </PermissionGuard>
          }
        />
      )}

      {!loading && !error && total > 0 && (
        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th scope="col" className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Nombre
                </th>
                <th scope="col" className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Tipo de selección
                </th>
                <th scope="col" className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Obligatorio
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
              {items.map((group) => (
                <GroupRow
                  key={group.id}
                  group={group}
                  canManage={canManage}
                  expanded={expandedId === group.id}
                  onToggleExpand={() => setExpandedId(expandedId === group.id ? null : group.id)}
                  onEdit={() => openEdit(group)}
                  onDeactivate={() => setConfirmTarget(group)}
                  onActivate={() => handleActivate(group)}
                />
              ))}
            </tbody>
          </table>
          {total > pageSize && (
            <div className="flex items-center justify-between gap-4 border-t border-gray-200 px-4 py-3">
              <p className="text-sm text-gray-500">
                Página {page} de {Math.max(1, Math.ceil(total / pageSize))}
              </p>
              <div className="flex items-center gap-2">
                <Button variant="secondary" size="sm" onClick={() => onPageChange(page - 1)} disabled={page <= 1}>
                  Anterior
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => onPageChange(page + 1)}
                  disabled={page >= Math.ceil(total / pageSize)}
                >
                  Siguiente
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      <Modal
        open={modalState !== null}
        onClose={closeModal}
        title={modalState?.mode === 'edit' ? 'Editar grupo de modificadores' : 'Nuevo grupo de modificadores'}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={closeModal} disabled={saving}>
              Cancelar
            </Button>
            <Button type="submit" form="grupo-modal-form" isLoading={saving}>
              Guardar
            </Button>
          </>
        }
      >
        <form id="grupo-modal-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Input
            label="Nombre"
            value={form.nombre}
            onChange={(event) => setForm({ ...form, nombre: event.target.value })}
            error={nombreError}
            disabled={saving}
            required
          />
          <Select
            label="Tipo de selección"
            value={form.tipo_seleccion}
            onChange={(event) => handleTipoSeleccionChange(event.target.value)}
            disabled={saving}
            options={[
              { value: 'unica', label: 'Única' },
              { value: 'multiple', label: 'Múltiple' },
            ]}
          />
          <label className="flex items-center gap-2 text-sm text-gray-700">
            <input
              type="checkbox"
              checked={form.obligatorio}
              onChange={(event) => setForm({ ...form, obligatorio: event.target.checked })}
              disabled={saving}
              className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
            />
            Obligatorio
          </label>
          <Input
            label="Mínimo de selecciones"
            type="number"
            value={form.min_selecciones}
            onChange={(event) => setForm({ ...form, min_selecciones: event.target.value })}
            disabled={saving}
          />
          <Input
            label="Máximo de selecciones"
            type="number"
            value={form.max_selecciones}
            onChange={(event) => setForm({ ...form, max_selecciones: event.target.value })}
            hint={form.tipo_seleccion === 'unica' ? 'Fijo en 1 para selección única.' : undefined}
            disabled={saving || form.tipo_seleccion === 'unica'}
          />
          {modalError && (
            <p role="alert" className="text-sm text-red-600">
              {modalError}
            </p>
          )}
        </form>
      </Modal>

      <ConfirmDialog
        open={confirmTarget !== null}
        title="Desactivar grupo de modificadores"
        description={
          confirmTarget
            ? `¿Confirmas desactivar "${confirmTarget.nombre}"? Dejará de poder asociarse a productos.`
            : undefined
        }
        confirmLabel="Desactivar"
        tone="danger"
        isLoading={deactivating}
        onConfirm={handleConfirmDeactivate}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  )
}

interface GroupRowProps {
  group: ModifierGroupResponse
  canManage: boolean
  expanded: boolean
  onToggleExpand: () => void
  onEdit: () => void
  onDeactivate: () => void
  onActivate: () => void
}

function GroupRow({ group, canManage, expanded, onToggleExpand, onEdit, onDeactivate, onActivate }: GroupRowProps) {
  return (
    <>
      <tr className="hover:bg-gray-50">
        <td className="px-4 py-2.5 text-sm text-gray-700">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onToggleExpand}
              aria-label={expanded ? `Colapsar ${group.nombre}` : `Expandir ${group.nombre}`}
              className="rounded p-0.5 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
            >
              {expanded ? (
                <ChevronDown className="h-4 w-4" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
            {group.nombre}
          </div>
        </td>
        <td className="px-4 py-2.5 text-sm text-gray-700">
          {group.tipo_seleccion === 'unica' ? 'Única' : 'Múltiple'}
        </td>
        <td className="px-4 py-2.5 text-sm text-gray-700">{group.obligatorio ? 'Sí' : 'No'}</td>
        <td className="px-4 py-2.5 text-sm text-gray-700">
          <StatusBadge value={group.activo} />
        </td>
        {canManage && (
          <td className="px-4 py-2.5 text-right text-sm text-gray-700">
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" size="sm" onClick={onEdit}>
                Editar
              </Button>
              {group.activo ? (
                <Button type="button" variant="ghost" size="sm" onClick={onDeactivate}>
                  Desactivar
                </Button>
              ) : (
                <Button type="button" variant="ghost" size="sm" onClick={onActivate}>
                  Activar
                </Button>
              )}
            </div>
          </td>
        )}
      </tr>
      {expanded && (
        <tr>
          <td colSpan={canManage ? 5 : 4} className="bg-gray-50 px-4 py-4">
            <ModifiersPanel groupId={group.id} canManage={canManage} />
          </td>
        </tr>
      )}
    </>
  )
}

function ModifiersPanel({ groupId, canManage }: { groupId: string; canManage: boolean }) {
  const toast = useToast()
  const modifiersResource = useApiResource(() => listModifiers(groupId, { limit: 200 }), true)
  const modifiers = modifiersResource.data?.items ?? []

  const [addingRow, setAddingRow] = useState(false)
  const [newNombre, setNewNombre] = useState('')
  const [newPrecio, setNewPrecio] = useState('')
  const [nombreError, setNombreError] = useState<string | undefined>(undefined)
  const [saving, setSaving] = useState(false)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  function openAddRow() {
    setNewNombre('')
    setNewPrecio('')
    setNombreError(undefined)
    setAddingRow(true)
  }

  async function handleAddModifier() {
    if (!newNombre.trim()) {
      setNombreError('El nombre es obligatorio')
      return
    }
    setSaving(true)
    try {
      await createModifier(groupId, {
        nombre: newNombre.trim(),
        precio_adicional: newPrecio.trim() || '0',
      })
      toast.success('Modificador creado correctamente.')
      setAddingRow(false)
      modifiersResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo crear el modificador.'
      if (message.toLowerCase().includes('nombre')) setNombreError(message)
      else toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  async function handleToggle(modifier: ModifierResponse) {
    setTogglingId(modifier.id)
    try {
      if (modifier.activo) await deactivateModifier(groupId, modifier.id)
      else await activateModifier(groupId, modifier.id)
      modifiersResource.reload()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : 'No se pudo cambiar el estado del modificador.'
      toast.error(message)
    } finally {
      setTogglingId(null)
    }
  }

  if (modifiersResource.loading) return <LoadingState label="Cargando modificadores…" />

  if (modifiersResource.error) {
    return (
      <ErrorState
        description="No se pudieron cargar los modificadores de este grupo."
        action={
          <Button variant="secondary" onClick={modifiersResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-3">
      {modifiers.length === 0 && !addingRow && (
        <p className="text-sm text-gray-500">Este grupo todavía no tiene modificadores.</p>
      )}

      {modifiers.length > 0 && (
        <table className="min-w-full divide-y divide-gray-200 bg-white">
          <thead>
            <tr>
              <th scope="col" className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                Nombre
              </th>
              <th scope="col" className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                Precio adicional
              </th>
              <th scope="col" className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
                Estado
              </th>
              {canManage && <th scope="col" className="px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-gray-500">Acciones</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {modifiers.map((modifier) => (
              <tr key={modifier.id}>
                <td className="px-3 py-2 text-sm text-gray-700">{modifier.nombre}</td>
                <td className="px-3 py-2 text-sm text-gray-700">${modifier.precio_adicional}</td>
                <td className="px-3 py-2 text-sm text-gray-700">
                  <StatusBadge value={modifier.activo} />
                </td>
                {canManage && (
                  <td className="px-3 py-2 text-right text-sm text-gray-700">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      isLoading={togglingId === modifier.id}
                      onClick={() => handleToggle(modifier)}
                    >
                      {modifier.activo ? 'Desactivar' : 'Activar'}
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {canManage && addingRow && (
        <div className="flex flex-wrap items-end gap-2 rounded-md border border-gray-200 bg-white p-3">
          <Input
            label="Nombre"
            value={newNombre}
            onChange={(event) => setNewNombre(event.target.value)}
            error={nombreError}
            disabled={saving}
          />
          <Input
            label="Precio adicional"
            type="number"
            value={newPrecio}
            onChange={(event) => setNewPrecio(event.target.value)}
            disabled={saving}
          />
          <Button type="button" size="sm" isLoading={saving} onClick={handleAddModifier}>
            Guardar
          </Button>
          <Button type="button" variant="secondary" size="sm" onClick={() => setAddingRow(false)} disabled={saving}>
            Cancelar
          </Button>
        </div>
      )}

      {canManage && !addingRow && (
        <div>
          <Button type="button" variant="secondary" size="sm" onClick={openAddRow}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Agregar modificador
          </Button>
        </div>
      )}
    </div>
  )
}
