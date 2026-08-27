import { describe, expect, it } from 'vitest'
import { subtractMoney, sumMoney } from './money'

describe('sumMoney', () => {
  it('suma varios montos sin arrastrar error de punto flotante', () => {
    expect(sumMoney(['0.10', '0.20'])).toBe('0.30')
  })

  it('suma vacío da 0.00', () => {
    expect(sumMoney([])).toBe('0.00')
  })

  it('suma montos grandes con decimales', () => {
    expect(sumMoney(['4000.00', '6000.00', '1500.50'])).toBe('11500.50')
  })
})

describe('subtractMoney', () => {
  it('resta exacta da 0.00', () => {
    expect(subtractMoney('10000.00', '10000.00')).toBe('0.00')
  })

  it('resta con saldo pendiente positivo', () => {
    expect(subtractMoney('10000.00', '4000.00')).toBe('6000.00')
  })

  it('resta con excedente (negativo)', () => {
    expect(subtractMoney('10000.00', '12000.00')).toBe('-2000.00')
  })
})
