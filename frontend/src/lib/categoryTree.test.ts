import { describe, expect, it } from 'vitest'
import { buildCategoryTreeRows } from './categoryTree'
import type { CategoryResponse } from '@/api/types'

function cat(overrides: Partial<CategoryResponse> & { id: string; nombre: string }): CategoryResponse {
  return {
    company_id: 'c1',
    parent_id: null,
    orden: 0,
    activo: true,
    ...overrides,
  }
}

describe('buildCategoryTreeRows', () => {
  it('ordena raíces y hijos por orden, luego nombre', () => {
    const categories = [
      cat({ id: 'b', nombre: 'Bebidas', orden: 1 }),
      cat({ id: 'a', nombre: 'Ají', orden: 0 }),
      cat({ id: 'c', nombre: 'Carnes', orden: 1 }),
    ]

    const rows = buildCategoryTreeRows(categories, new Set())

    expect(rows.map((r) => r.category.id)).toEqual(['a', 'b', 'c'])
    expect(rows.every((r) => r.depth === 0)).toBe(true)
  })

  it('intercala hijos justo después de su padre, con profundidad incremental', () => {
    const categories = [
      cat({ id: 'bebidas', nombre: 'Bebidas' }),
      cat({ id: 'gaseosas', nombre: 'Gaseosas', parent_id: 'bebidas' }),
      cat({ id: 'cola', nombre: 'Cola', parent_id: 'gaseosas' }),
      cat({ id: 'carnes', nombre: 'Carnes' }),
    ]

    const rows = buildCategoryTreeRows(categories, new Set())

    expect(rows.map((r) => [r.category.id, r.depth])).toEqual([
      ['bebidas', 0],
      ['gaseosas', 1],
      ['cola', 2],
      ['carnes', 0],
    ])
  })

  it('marca hasChildren correctamente', () => {
    const categories = [
      cat({ id: 'bebidas', nombre: 'Bebidas' }),
      cat({ id: 'gaseosas', nombre: 'Gaseosas', parent_id: 'bebidas' }),
      cat({ id: 'carnes', nombre: 'Carnes' }),
    ]

    const rows = buildCategoryTreeRows(categories, new Set())
    const byId = new Map(rows.map((r) => [r.category.id, r.hasChildren]))

    expect(byId.get('bebidas')).toBe(true)
    expect(byId.get('gaseosas')).toBe(false)
    expect(byId.get('carnes')).toBe(false)
  })

  it('omite los descendientes de una categoría colapsada', () => {
    const categories = [
      cat({ id: 'bebidas', nombre: 'Bebidas' }),
      cat({ id: 'gaseosas', nombre: 'Gaseosas', parent_id: 'bebidas' }),
      cat({ id: 'cola', nombre: 'Cola', parent_id: 'gaseosas' }),
      cat({ id: 'carnes', nombre: 'Carnes' }),
    ]

    const rows = buildCategoryTreeRows(categories, new Set(['bebidas']))

    expect(rows.map((r) => r.category.id)).toEqual(['bebidas', 'carnes'])
  })

  it('con lista vacía devuelve lista vacía', () => {
    expect(buildCategoryTreeRows([], new Set())).toEqual([])
  })
})
