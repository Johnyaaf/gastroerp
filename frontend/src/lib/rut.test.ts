import { describe, expect, it } from 'vitest'
import { isValidRut } from './rut'

describe('isValidRut', () => {
  it('acepta un RUT válido sin formato', () => {
    expect(isValidRut('123456785')).toBe(true)
  })

  it('acepta un RUT válido con puntos y guión', () => {
    expect(isValidRut('12.345.678-5')).toBe(true)
  })

  it('acepta un dígito verificador K en mayúscula y minúscula', () => {
    expect(isValidRut('1.000.005-K')).toBe(true)
    expect(isValidRut('1.000.005-k')).toBe(true)
  })

  it('rechaza un dígito verificador incorrecto', () => {
    expect(isValidRut('12.345.678-9')).toBe(false)
  })

  it('rechaza texto que no es numérico en la parte del número', () => {
    expect(isValidRut('ABC-5')).toBe(false)
  })

  it('rechaza un RUT demasiado corto', () => {
    expect(isValidRut('5')).toBe(false)
  })

  it('rechaza un string vacío', () => {
    expect(isValidRut('')).toBe(false)
  })
})
