import { describe, expect, it } from 'vitest'
import { formatDateTime } from './datetime'

describe('formatDateTime', () => {
  it('incluye fecha y hora legibles, sin lanzar con un ISO real del backend', () => {
    const result = formatDateTime('2026-08-27T14:05:00Z')
    expect(result).toMatch(/2026/)
    expect(result).toMatch(/\d{1,2}:\d{2}/)
  })
})
