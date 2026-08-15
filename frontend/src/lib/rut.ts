/**
 * Validación de RUT chileno (dígito verificador módulo 11), espejo exacto
 * del algoritmo del backend (backend/gastroerp/domain/companies/validators.py)
 * para que el frontend rechace un RUT inválido antes de llamar a la API
 * (05_FRONTEND_MODULE_01_SPEC.md §2.3: "validado con dígito verificador en
 * el frontend, además de la validación del backend"). El backend sigue
 * siendo la autoridad final — esta validación es solo para dar feedback
 * inmediato.
 */
export function computeCheckDigit(number: number): string {
  let total = 0
  let factor = 2
  for (const digit of String(number).split('').reverse()) {
    total += Number(digit) * factor
    factor = factor === 7 ? 2 : factor + 1
  }
  const remainder = 11 - (total % 11)
  if (remainder === 11) return '0'
  if (remainder === 10) return 'K'
  return String(remainder)
}

export function isValidRut(rut: string): boolean {
  const cleaned = rut.replaceAll('.', '').replaceAll('-', '').trim().toUpperCase()
  if (cleaned.length < 2) return false
  const numberPart = cleaned.slice(0, -1)
  const checkDigit = cleaned.slice(-1)
  if (!/^\d+$/.test(numberPart)) return false
  return computeCheckDigit(Number(numberPart)) === checkDigit
}
