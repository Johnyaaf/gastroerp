import { Building2, LayoutDashboard, MapPin, ShieldCheck, Users, type LucideIcon } from 'lucide-react'

/**
 * Navegación del sidebar. Se amplía a medida que se construyen las
 * pantallas de 04_MODULE_01_SPEC.md §D, no antes (Bloque 1: Empresa y
 * Locales; Bloque 2: Usuarios y Roles/permisos; el resto del grupo
 * "Configuración" de 05_FRONTEND_MODULE_01_SPEC.md §1 llega en incrementos
 * futuros).
 */
export interface NavItem {
  label: string
  to: string
  icon: LucideIcon
  /** Si se define, el ítem solo se muestra a usuarios con este permiso exacto (resuelto server-side vía /auth/me). */
  permission?: string
}

export const NAV_ITEMS: NavItem[] = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'Empresa', to: '/empresa', icon: Building2, permission: 'company.manage' },
  { label: 'Locales', to: '/locales', icon: MapPin, permission: 'locations.view' },
  { label: 'Usuarios', to: '/usuarios', icon: Users, permission: 'users.view' },
  { label: 'Roles y permisos', to: '/roles', icon: ShieldCheck, permission: 'roles.view' },
]
