/**
 * Aritmética monetaria en centavos (09_FRONTEND_MODULE_03_SPEC.md §7.3,
 * Bloque 2 de Caja): el backend siempre devuelve montos como string
 * `NUMERIC(12,2)` (ej. "10000.00"). Sumar/restar esos strings como
 * `Number` flotante directo arrastra el error de precisión clásico de JS
 * (`0.1 + 0.2 !== 0.3`) — acá se opera en centavos (enteros) y se formatea
 * de vuelta a 2 decimales, mismo formato que el backend.
 *
 * Uso exclusivamente para VALORES INFORMATIVOS mostrados en pantalla (venta,
 * pagos registrados, saldo pendiente) — nunca para decidir si una operación
 * puede ejecutarse: eso lo sigue validando el backend (§L, "ninguna
 * operación optimista").
 */

function toCents(value: string): number {
  return Math.round(Number(value) * 100)
}

function fromCents(cents: number): string {
  return (cents / 100).toFixed(2)
}

export function sumMoney(values: string[]): string {
  return fromCents(values.reduce((acc, value) => acc + toCents(value), 0))
}

export function subtractMoney(a: string, b: string): string {
  return fromCents(toCents(a) - toCents(b))
}
