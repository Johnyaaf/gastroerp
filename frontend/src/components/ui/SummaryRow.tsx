/**
 * Renglón label/valor de un resumen (09_FRONTEND_MODULE_03_SPEC.md §7.3,
 * §7.6: panel de cobro y resumen de turno comparten exactamente este mismo
 * patrón visual — venta/pagos/saldo/propina en uno, esperado/contado/
 * diferencia en el otro). El caller controla el formato completo de
 * `value` (incluido el "$") — este componente no asume que todo valor es
 * monetario.
 */
export function SummaryRow({
  label,
  value,
  emphasis,
  muted,
}: {
  label: string
  value: string
  emphasis?: boolean
  muted?: boolean
}) {
  return (
    <div
      className={`flex items-center justify-between gap-4 ${
        emphasis ? 'font-semibold text-gray-900' : muted ? 'text-gray-500' : 'text-gray-700'
      }`}
    >
      <span>{label}</span>
      <span>{value}</span>
    </div>
  )
}
