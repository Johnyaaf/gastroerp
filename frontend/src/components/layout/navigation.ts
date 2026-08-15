/**
 * Navegación del sidebar. Deliberadamente mínima en este incremento (solo
 * Dashboard tiene pantalla real) — se amplía a medida que se construyen las
 * pantallas de 04_MODULE_01_SPEC.md §D, no antes.
 */
export interface NavItem {
  label: string
  to: string
  icon: string
}

export const NAV_ITEMS: NavItem[] = [{ label: 'Dashboard', to: '/', icon: '⌂' }]
