import type { CategoryResponse } from '@/api/types'

export interface CategoryTreeRow {
  category: CategoryResponse
  depth: number
  hasChildren: boolean
}

/**
 * Aplana `categories` (lista plana con `parent_id`) en orden de árbol
 * (depth-first, hermanos ordenados por `orden` y luego `nombre`), con la
 * profundidad de cada fila para indentar — implementación de "tabla plana
 * con indentación" que 05_FRONTEND_MODULE_01_SPEC.md §2.7 acepta como
 * alternativa igualmente válida al árbol interactivo. Las filas cuyo
 * ancestro esté en `collapsedIds` se omiten (colapso real, no solo visual).
 */
export function buildCategoryTreeRows(
  categories: CategoryResponse[],
  collapsedIds: ReadonlySet<string>,
): CategoryTreeRow[] {
  const byParent = new Map<string | null, CategoryResponse[]>()
  for (const category of categories) {
    const key = category.parent_id
    const siblings = byParent.get(key) ?? []
    siblings.push(category)
    byParent.set(key, siblings)
  }
  for (const siblings of byParent.values()) {
    siblings.sort((a, b) => a.orden - b.orden || a.nombre.localeCompare(b.nombre))
  }

  const rows: CategoryTreeRow[] = []

  function visit(parentId: string | null, depth: number) {
    const siblings = byParent.get(parentId) ?? []
    for (const category of siblings) {
      const children = byParent.get(category.id) ?? []
      rows.push({ category, depth, hasChildren: children.length > 0 })
      if (children.length > 0 && !collapsedIds.has(category.id)) {
        visit(category.id, depth + 1)
      }
    }
  }

  visit(null, 0)
  return rows
}
