import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'

export function Topbar({ onOpenMobileNav }: { onOpenMobileNav: () => void }) {
  const { me, logout } = useAuth()
  const { locations, selectedLocationId, selectLocation } = useActiveLocation()
  const navigate = useNavigate()
  const [loggingOut, setLoggingOut] = useState(false)

  const handleLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setLoggingOut(false)
    }
  }

  return (
    <header className="flex h-14 items-center justify-between gap-4 border-b border-gray-200 bg-white px-4">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileNav}
          className="rounded-md p-2 text-gray-500 hover:bg-gray-100 md:hidden"
          aria-label="Abrir menú"
        >
          ☰
        </button>
        <span className="hidden text-sm font-medium text-gray-500 sm:inline">
          {me?.company.razon_social}
        </span>
      </div>

      <div className="flex items-center gap-3">
        {locations.length > 1 && (
          <label className="hidden items-center gap-2 text-sm text-gray-600 sm:flex">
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
        )}

        <div className="flex items-center gap-2 text-sm">
          <div className="hidden text-right sm:block">
            <p className="font-medium text-gray-900">{me?.user.nombre}</p>
            <p className="text-xs text-gray-500">{me?.role.nombre}</p>
          </div>
          <div
            className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-sm font-semibold text-brand-700"
            aria-hidden="true"
          >
            {me?.user.nombre.charAt(0).toUpperCase()}
          </div>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          disabled={loggingOut}
          className="rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-50"
        >
          {loggingOut ? 'Saliendo…' : 'Cerrar sesión'}
        </button>
      </div>
    </header>
  )
}
