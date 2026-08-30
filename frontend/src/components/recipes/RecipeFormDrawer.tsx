import { useMemo, useState, type FormEvent } from 'react'
import { ApiError } from '@/api/client'
import { createRecipe, listIngredients, listUnitsOfMeasure, updateRecipe, type RecipeItemPayload } from '@/api/resources'
import type { RecipeResponse } from '@/api/types'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'

interface RecipeItemRow {
  key: string
  ingredient_id: string
  cantidad: string
  unit_of_measure_id: string
  merma_pct: string
  es_opcional: boolean
  es_descontable: boolean
}

function newRow(): RecipeItemRow {
  return {
    key: crypto.randomUUID(),
    ingredient_id: '',
    cantidad: '',
    unit_of_measure_id: '',
    merma_pct: '0',
    es_opcional: false,
    es_descontable: true,
  }
}

interface FormState {
  product_id: string
  rendimiento_porciones: string
  items: RecipeItemRow[]
}

function emptyForm(productId: string): FormState {
  return { product_id: productId, rendimiento_porciones: '1', items: [newRow()] }
}

function toFormState(recipe: RecipeResponse): FormState {
  return {
    product_id: recipe.product_id,
    rendimiento_porciones: String(recipe.rendimiento_porciones),
    items: recipe.items.map((item) => ({
      key: item.id,
      ingredient_id: item.ingredient_id,
      cantidad: item.cantidad,
      unit_of_measure_id: item.unit_of_measure_id,
      merma_pct: item.merma_pct,
      es_opcional: item.es_opcional,
      es_descontable: item.es_descontable,
    })),
  }
}

interface FieldErrors {
  product_id?: string
  rendimiento_porciones?: string
  items?: string
  rows: Record<string, { ingredient_id?: string; cantidad?: string; unit_of_measure_id?: string; merma_pct?: string }>
}

function validate(form: FormState): { errors: FieldErrors; valid: boolean } {
  const errors: FieldErrors = { rows: {} }

  if (!form.product_id) errors.product_id = 'Debe seleccionar un producto'

  const rendimiento = Number(form.rendimiento_porciones)
  if (!form.rendimiento_porciones.trim() || !Number.isInteger(rendimiento) || rendimiento < 1) {
    errors.rendimiento_porciones = 'Debe ser un número entero de al menos 1'
  }

  if (form.items.length === 0) {
    errors.items = 'La receta debe tener al menos un ingrediente'
  }

  for (const row of form.items) {
    const rowErrors: { ingredient_id?: string; cantidad?: string; unit_of_measure_id?: string; merma_pct?: string } = {}
    if (!row.ingredient_id) rowErrors.ingredient_id = 'Debe seleccionar un ingrediente'
    const cantidad = Number(row.cantidad)
    if (!row.cantidad.trim() || !Number.isFinite(cantidad) || cantidad <= 0) {
      rowErrors.cantidad = 'Debe ser mayor a 0'
    }
    if (!row.unit_of_measure_id) rowErrors.unit_of_measure_id = 'Debe seleccionar una unidad'
    const merma = row.merma_pct.trim() === '' ? 0 : Number(row.merma_pct)
    if (!Number.isFinite(merma) || merma < 0 || merma >= 1) {
      rowErrors.merma_pct = 'Debe ser un número entre 0 y 1 (ej. 0.10 = 10%)'
    }
    if (Object.keys(rowErrors).length > 0) errors.rows[row.key] = rowErrors
  }

  const valid =
    !errors.product_id && !errors.rendimiento_porciones && !errors.items && Object.keys(errors.rows).length === 0

  return { errors, valid }
}

function toPayloadItems(items: RecipeItemRow[]): RecipeItemPayload[] {
  return items.map((row) => ({
    ingredient_id: row.ingredient_id,
    cantidad: row.cantidad.trim(),
    unit_of_measure_id: row.unit_of_measure_id,
    merma_pct: row.merma_pct.trim() === '' ? '0' : row.merma_pct.trim(),
    es_opcional: row.es_opcional,
    es_descontable: row.es_descontable,
  }))
}

export interface RecipeFormDrawerProps {
  mode: 'create' | 'edit' | 'view'
  /** Obligatorio en 'edit'/'view'; ignorado en 'create'. */
  recipe: RecipeResponse | null
  /** Producto fijo para 'create' (contextualizado — ej. tab Receta de
   * Producto, Bloque 2). Si se omite en 'create', el producto se elige vía
   * `productOptions` (pantalla standalone de Recetas, Bloque 1). */
  fixedProduct?: { id: string; label: string }
  productOptions?: { value: string; label: string }[]
  /** Resuelve el nombre del producto en 'edit'/'view' (selector bloqueado). */
  resolveProductLabel?: (productId: string) => string
  onClose: () => void
  onSaved: () => void
}

/**
 * Drawer de crear/editar/ver receta — compartido entre la pantalla
 * standalone de Recetas (Bloque 1) y el tab "Receta" de Producto (Bloque 2,
 * 11_FRONTEND_MODULE_04_SPEC.md §E.2/§E.3): misma pantalla/lógica,
 * contextualizada según quién la use.
 *
 * "Editar" una receta vigente NUNCA edita in-place: `PATCH /recipes/{id}`
 * cierra la versión vigente y crea una nueva (10_MODULE_04_SPEC.md §E) — por
 * eso el submit de `mode: 'edit'` no llama al backend directamente, abre un
 * `ConfirmDialog` con la advertencia explícita primero ("nunca una edición
 * silenciosa").
 *
 * Se espera que el caller monte/desmonte este componente por completo al
 * abrir/cerrar (no que lo mantenga montado alternando un prop `open`) — así
 * el estado interno del formulario siempre nace limpio en cada apertura,
 * sin necesidad de un efecto de sincronización.
 */
export function RecipeFormDrawer({
  mode,
  recipe,
  fixedProduct,
  productOptions,
  resolveProductLabel,
  onClose,
  onSaved,
}: RecipeFormDrawerProps) {
  const toast = useToast()

  const ingredientsResource = useApiResource(() => listIngredients({ limit: 200 }), true)
  const ingredients = useMemo(() => ingredientsResource.data?.items ?? [], [ingredientsResource.data])

  const unitsResource = useApiResource(() => listUnitsOfMeasure({ limit: 200 }), true)
  const units = useMemo(() => unitsResource.data?.items ?? [], [unitsResource.data])

  const [form, setForm] = useState<FormState>(() =>
    mode === 'create' ? emptyForm(fixedProduct?.id ?? '') : toFormState(recipe!),
  )
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({ rows: {} })
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmNewVersion, setConfirmNewVersion] = useState(false)

  const readOnly = mode === 'view'
  const productLocked = mode !== 'create' || Boolean(fixedProduct)

  function addRow() {
    setForm((prev) => ({ ...prev, items: [...prev.items, newRow()] }))
  }

  function removeRow(key: string) {
    setForm((prev) => ({ ...prev, items: prev.items.filter((row) => row.key !== key) }))
  }

  function updateRow(key: string, patch: Partial<RecipeItemRow>) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    }))
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setDrawerError(null)

    const { errors, valid } = validate(form)
    setFieldErrors(errors)
    if (!valid) return

    if (mode === 'edit') {
      setConfirmNewVersion(true)
      return
    }
    void doCreate()
  }

  async function doCreate() {
    setSaving(true)
    try {
      await createRecipe({
        product_id: form.product_id,
        rendimiento_porciones: Number(form.rendimiento_porciones),
        items: toPayloadItems(form.items),
      })
      toast.success('Receta creada correctamente.')
      onSaved()
    } catch (err) {
      setDrawerError(
        err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.',
      )
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmNewVersion() {
    if (mode !== 'edit' || !recipe) return
    setSaving(true)
    try {
      await updateRecipe(recipe.id, {
        rendimiento_porciones: Number(form.rendimiento_porciones),
        items: toPayloadItems(form.items),
      })
      toast.success('Se creó una nueva versión de la receta. La anterior quedó archivada.')
      setConfirmNewVersion(false)
      onSaved()
    } catch (err) {
      setConfirmNewVersion(false)
      setDrawerError(
        err instanceof ApiError ? err.message || 'No se pudo guardar.' : 'No se pudo conectar con el servidor. Intenta nuevamente.',
      )
    } finally {
      setSaving(false)
    }
  }

  const ingredientOptions = [
    { value: '', label: 'Selecciona un ingrediente' },
    ...ingredients.map((i) => ({ value: i.id, label: i.nombre })),
  ]
  const unitOptions = [
    { value: '', label: 'Selecciona una unidad' },
    ...units.map((u) => ({ value: u.id, label: u.nombre })),
  ]
  const lockedProductLabel = fixedProduct?.label ?? (resolveProductLabel ? resolveProductLabel(form.product_id) : '—')

  return (
    <>
      <Drawer
        open
        onClose={() => {
          if (!saving) onClose()
        }}
        title={
          mode === 'edit'
            ? 'Editar receta (crea una nueva versión)'
            : mode === 'view'
              ? 'Receta (versión histórica, solo lectura)'
              : 'Nueva receta'
        }
        footer={
          readOnly ? (
            <Button type="button" variant="secondary" onClick={onClose}>
              Cerrar detalle
            </Button>
          ) : (
            <>
              <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
                Cancelar
              </Button>
              <Button type="submit" form="recetas-drawer-form" isLoading={saving}>
                Guardar
              </Button>
            </>
          )
        }
      >
        <form id="recetas-drawer-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          <Select
            label="Producto"
            value={form.product_id}
            onChange={(event) => setForm({ ...form, product_id: event.target.value })}
            error={fieldErrors.product_id}
            disabled={saving || productLocked}
            options={productLocked ? [{ value: form.product_id, label: lockedProductLabel }] : (productOptions ?? [])}
          />
          <Input
            label="Rendimiento (porciones)"
            type="number"
            min={1}
            step={1}
            value={form.rendimiento_porciones}
            onChange={(event) => setForm({ ...form, rendimiento_porciones: event.target.value })}
            error={fieldErrors.rendimiento_porciones}
            disabled={saving || readOnly}
            required
          />

          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">Ingredientes de la receta</span>
              {!readOnly && (
                <Button type="button" variant="secondary" size="sm" onClick={addRow}>
                  Agregar ingrediente
                </Button>
              )}
            </div>
            {fieldErrors.items && (
              <p role="alert" className="text-sm text-red-600">
                {fieldErrors.items}
              </p>
            )}
            {form.items.map((row, index) => {
              const rowErrors = fieldErrors.rows[row.key] ?? {}
              return (
                <div key={row.key} className="flex flex-col gap-2 rounded-md border border-gray-200 p-3">
                  <Select
                    label={`Ingrediente ${index + 1}`}
                    value={row.ingredient_id}
                    onChange={(event) => updateRow(row.key, { ingredient_id: event.target.value })}
                    error={rowErrors.ingredient_id}
                    disabled={saving || readOnly}
                    options={ingredientOptions}
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      label="Cantidad"
                      type="number"
                      step="0.0001"
                      min={0}
                      value={row.cantidad}
                      onChange={(event) => updateRow(row.key, { cantidad: event.target.value })}
                      error={rowErrors.cantidad}
                      disabled={saving || readOnly}
                    />
                    <Select
                      label="Unidad"
                      value={row.unit_of_measure_id}
                      onChange={(event) => updateRow(row.key, { unit_of_measure_id: event.target.value })}
                      error={rowErrors.unit_of_measure_id}
                      disabled={saving || readOnly}
                      options={unitOptions}
                    />
                  </div>
                  <Input
                    label="Merma (%)"
                    type="number"
                    step="0.01"
                    min={0}
                    max={0.99}
                    value={row.merma_pct}
                    onChange={(event) => updateRow(row.key, { merma_pct: event.target.value })}
                    error={rowErrors.merma_pct}
                    hint="Fracción entre 0 y 1 (ej. 0.10 = 10% de merma)"
                    disabled={saving || readOnly}
                  />
                  <div className="flex flex-wrap gap-4">
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={row.es_opcional}
                        onChange={(event) => updateRow(row.key, { es_opcional: event.target.checked })}
                        disabled={saving || readOnly}
                        className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                      />
                      Opcional
                    </label>
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={row.es_descontable}
                        onChange={(event) => updateRow(row.key, { es_descontable: event.target.checked })}
                        disabled={saving || readOnly}
                        className="h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-600"
                      />
                      Descuenta stock
                    </label>
                  </div>
                  {!readOnly && form.items.length > 1 && (
                    <div className="flex justify-end">
                      <Button type="button" variant="ghost" size="sm" onClick={() => removeRow(row.key)}>
                        Quitar
                      </Button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          {drawerError && (
            <p role="alert" className="text-sm text-red-600">
              {drawerError}
            </p>
          )}
        </form>
      </Drawer>

      <ConfirmDialog
        open={confirmNewVersion}
        title="Crear nueva versión de la receta"
        description="Esto creará una nueva versión de la receta; la versión anterior queda archivada, no se pierde."
        confirmLabel="Crear nueva versión"
        tone="primary"
        isLoading={saving}
        onConfirm={handleConfirmNewVersion}
        onCancel={() => setConfirmNewVersion(false)}
      />
    </>
  )
}
