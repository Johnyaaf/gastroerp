import { describe, expect, it } from 'vitest'
import { toLimitOffset, totalPages } from './pagination'

describe('toLimitOffset', () => {
  it('calcula offset 0 para la primera página', () => {
    expect(toLimitOffset(1, 20)).toEqual({ limit: 20, offset: 0 })
  })

  it('calcula el offset correcto para páginas siguientes', () => {
    expect(toLimitOffset(3, 20)).toEqual({ limit: 20, offset: 40 })
  })

  it('nunca produce una página negativa', () => {
    expect(toLimitOffset(0, 20)).toEqual({ limit: 20, offset: 0 })
    expect(toLimitOffset(-5, 20)).toEqual({ limit: 20, offset: 0 })
  })
})

describe('totalPages', () => {
  it('redondea hacia arriba', () => {
    expect(totalPages(41, 20)).toBe(3)
  })

  it('devuelve al menos 1 página aunque no haya elementos', () => {
    expect(totalPages(0, 20)).toBe(1)
  })
})
