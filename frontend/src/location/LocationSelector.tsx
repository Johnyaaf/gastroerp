import { useActiveLocation } from './LocationContext'

/**
 * Dropdown de "local activo" (05_FRONTEND_MODULE_01_SPEC.md §1, §6). Solo se
 * renderiza si el usuario tiene 2+ locales autorizados — con uno solo se usa
 * ese local sin pedir que elija, tal como especifica el documento.
 */
export function LocationSelector({ className = '' }: { className?: string }) {
  const { locations, selectedLocationId, selectLocation } = useActiveLocation()

  if (locations.length <= 1) return null

  return (
    <label className={`flex items-center gap-2 text-sm text-gray-600 ${className}`}>
      Local:
      <select
        value={selectedLocationId ?? ''}
        onChange={(event) => selectLocation(event.target.value)}
        className="rounded-md border border-gray-300 py-1 pl-2 pr-7 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600"
      >
        {locations.map((location) => (
          <option key={location.id} value={location.id}>
            {location.nombre}
          </option>
        ))}
      </select>
    </label>
  )
}
