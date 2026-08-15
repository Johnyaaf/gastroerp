import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useAuth } from '@/auth/AuthContext'
import type { MeLocation } from '@/api/types'

const STORAGE_KEY = 'gastroerp.selected_location_id'

interface LocationContextValue {
  /** Locales autorizados del usuario actual (ver /auth/me). */
  locations: MeLocation[]
  selectedLocationId: string | null
  selectedLocation: MeLocation | null
  selectLocation: (id: string) => void
}

const LocationContext = createContext<LocationContextValue | null>(null)

export function LocationProvider({ children }: { children: ReactNode }) {
  const { me } = useAuth()
  const locations = useMemo(() => me?.locations ?? [], [me])
  const [selectedLocationId, setSelectedLocationId] = useState<string | null>(null)

  // Reconcilia la selección persistida con los locales realmente
  // autorizados cada vez que cambia el usuario autenticado (login/logout,
  // o si un ADMIN le reasigna locales).
  useEffect(() => {
    if (locations.length === 0) {
      setSelectedLocationId(null)
      return
    }
    let stored: string | null = null
    try {
      stored = localStorage.getItem(STORAGE_KEY)
    } catch {
      stored = null
    }
    const isValid = stored !== null && locations.some((loc) => loc.id === stored)
    setSelectedLocationId(isValid ? stored : (locations[0]?.id ?? null))
  }, [locations])

  const selectLocation = (id: string) => {
    if (!locations.some((loc) => loc.id === id)) return
    setSelectedLocationId(id)
    try {
      localStorage.setItem(STORAGE_KEY, id)
    } catch {
      // Sin persistencia disponible: la selección igual funciona para esta sesión.
    }
  }

  const selectedLocation = locations.find((loc) => loc.id === selectedLocationId) ?? null

  const value: LocationContextValue = {
    locations,
    selectedLocationId,
    selectedLocation,
    selectLocation,
  }

  return <LocationContext.Provider value={value}>{children}</LocationContext.Provider>
}

export function useActiveLocation(): LocationContextValue {
  const ctx = useContext(LocationContext)
  if (!ctx) throw new Error('useActiveLocation debe usarse dentro de <LocationProvider>')
  return ctx
}
