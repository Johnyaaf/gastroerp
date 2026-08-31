import { describe, expect, it } from 'vitest'
import { formatDate, formatDateTime } from './datetime'

describe('formatDateTime', () => {
  it('incluye fecha y hora legibles, sin lanzar con un ISO real del backend', () => {
    const result = formatDateTime('2026-08-27T14:05:00Z')
    expect(result).toMatch(/2026/)
    expect(result).toMatch(/\d{1,2}:\d{2}/)
  })
})

describe('formatDate', () => {
  it('formatea un date puro (YYYY-MM-DD) sin componente de hora', () => {
    const result = formatDate('2026-08-31')
    expect(result).toMatch(/2026/)
    expect(result).not.toMatch(/\d{1,2}:\d{2}/)
  })

  it('no corre un día por interpretar la fecha como UTC medianoche', () => {
    // Regresión real: `new Date('2026-08-31')` es medianoche UTC — en un
    // huso con offset negativo (ej. UTC-3/-4) eso se formatea como 30, no
    // 31, si se usa el constructor de un solo argumento directo.
    const result = formatDate('2026-08-31')
    expect(result).toContain('31')
  })

  it('el día 1 de un mes no corre al último día del mes anterior', () => {
    const result = formatDate('2026-01-01')
    expect(result).toContain('01')
    expect(result).toMatch(/2026/)
  })
})
