import {
  ArrowLeftRight,
  Ban,
  Banknote,
  BookOpen,
  Building2,
  ChefHat,
  ClipboardList,
  CreditCard,
  History,
  LayoutDashboard,
  LayoutGrid,
  MapPin,
  Package,
  PackageCheck,
  Puzzle,
  Ruler,
  ShieldCheck,
  Store,
  Tags,
  Truck,
  Users,
  Wallet,
  Wheat,
  type LucideIcon,
} from 'lucide-react'

/**
 * Navegación del sidebar. Se amplía a medida que se construyen las
 * pantallas de 04_MODULE_01_SPEC.md §D, no antes (Bloque 1: Empresa y
 * Locales; Bloque 2: Usuarios y Roles/permisos; Bloque 3: Categorías,
 * Estaciones, Medios de pago, Terminales, Motivos de cancelación; Bloque 4:
 * Mesas; Bloque 5: Productos, Variantes y Modificadores — el último bloque
 * del Módulo 01). "Cajas" se agrega en 09_FRONTEND_MODULE_03_SPEC.md Bloque 1
 * (§7.2, §12: decisión cerrada — vive acá, junto a Locales y Medios de pago,
 * no en el modo POS). "Turnos" (Bloque 3, §7.7) va al lado: es consulta de
 * solo lectura (historial), no una acción operativa del POS en curso —
 * mismo criterio que separó "Cajas" del modo POS; el turno EN CURSO
 * (movimientos/cierre, §7.5/§7.6) sí vive en el POS (`/pos/turno`), porque
 * ese es un flujo activo atado al turno abierto.
 *
 * Placement de "Turnos" **confirmado, no es un gap** (verificado después
 * de cerrar el Bloque 3, con evidencia real de código — no hay ninguna
 * "agrupación Configuración" implementada en `Sidebar.tsx`: cada `NavItem`
 * se filtra individualmente por su propio `permission` vía
 * `hasAnyPermission`, sin noción de grupo/sección. `05_FRONTEND_MODULE_01_SPEC.md
 * §1` describe una agrupación visual en la documentación, pero el código
 * nunca la implementó como mecanismo de visibilidad — la visibilidad real
 * es 100% por permiso individual). CAJERO tiene `cash_sessions.view` en su
 * preset (`backend/gastroerp/domain/permissions/catalog.py`,
 * `_CASH_SESSIONS_ALL_PERMISSIONS` vía `_CAJA_CAJERO_PERMISSIONS`), así que
 * SÍ ve este ítem y SÍ puede navegar a `/turnos` — no queda atrapado detrás
 * de ningún panel administrativo oculto para su rol. Test dedicado:
 * `pages/HistorialTurnosPage.access.test.tsx`.
 */
export interface NavItem {
  label: string
  to: string
  icon: LucideIcon
  /**
   * Si se define, el ítem solo se muestra a usuarios con este permiso
   * exacto (resuelto server-side vía /auth/me). Un array exige CUALQUIERA
   * de los permisos listados (OR, no AND) — ej. el modo POS, visible con
   * `orders.create` O `orders.view` (07_FRONTEND_MODULE_02_SPEC.md §D).
   * Sin definir = visible para cualquier usuario autenticado.
   */
  permission?: string | string[]
}

export const NAV_ITEMS: NavItem[] = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'POS', to: '/pos', icon: Store, permission: ['orders.create', 'orders.view'] },
  { label: 'Productos', to: '/productos', icon: Package, permission: 'products.view' },
  { label: 'Modificadores', to: '/modificadores', icon: Puzzle, permission: 'modifier_groups.view' },
  // 10_MODULE_04_SPEC.md / 11_FRONTEND_MODULE_04_SPEC.md, Bloque 1: Recetas
  // es pantalla propia además de tab de producto (§I, Bloque 2, no
  // implementado todavía) — no son excluyentes.
  { label: 'Recetas', to: '/recetas', icon: BookOpen, permission: 'recipes.view' },
  { label: 'Ingredientes', to: '/ingredientes', icon: Wheat, permission: 'ingredients.view' },
  // Bloque 3 (§E.6): trazabilidad de solo lectura, gateada por
  // `inventory.view` — el mismo permiso que GET /ingredients/{id}/stocks
  // (ADMIN/GERENTE/BODEGA únicamente, backend ya cerrado).
  { label: 'Movimientos de inventario', to: '/movimientos-inventario', icon: ArrowLeftRight, permission: 'inventory.view' },
  { label: 'Unidades de medida', to: '/unidades-de-medida', icon: Ruler, permission: 'units_of_measure.view' },
  // 12_MODULE_05_SPEC.md / 13_FRONTEND_MODULE_05_SPEC.md §D (Bloque 1):
  // panel administrativo, junto a Ingredientes/Recetas/Cajas — no en el
  // modo POS, mismo criterio ya aplicado a todo el Módulo 04.
  { label: 'Proveedores', to: '/proveedores', icon: Truck, permission: 'suppliers.view' },
  {
    label: 'Órdenes de compra',
    to: '/ordenes-compra',
    icon: ClipboardList,
    permission: 'purchase_orders.view',
  },
  // Bloque 3: pantalla real (ver RecepcionesPage.tsx) — reemplaza el
  // placeholder de ruta del Bloque 2, ahora sí con su propio ítem de
  // navegación.
  { label: 'Recepciones', to: '/recepciones', icon: PackageCheck, permission: 'purchases.view' },
  { label: 'Categorías', to: '/categorias', icon: Tags, permission: 'categories.view' },
  { label: 'Estaciones de cocina', to: '/estaciones', icon: ChefHat, permission: 'kitchen_stations.view' },
  { label: 'Medios de pago', to: '/medios-de-pago', icon: Wallet, permission: 'payment_methods.view' },
  { label: 'Terminales POS', to: '/terminales', icon: CreditCard, permission: 'pos_terminals.view' },
  { label: 'Cajas', to: '/cajas', icon: Banknote, permission: 'cash_registers.view' },
  { label: 'Turnos', to: '/turnos', icon: History, permission: 'cash_sessions.view' },
  { label: 'Mesas', to: '/mesas', icon: LayoutGrid, permission: 'tables.view' },
  { label: 'Motivos de cancelación', to: '/motivos-cancelacion', icon: Ban },
  { label: 'Empresa', to: '/empresa', icon: Building2, permission: 'company.manage' },
  { label: 'Locales', to: '/locales', icon: MapPin, permission: 'locations.view' },
  { label: 'Usuarios', to: '/usuarios', icon: Users, permission: 'users.view' },
  { label: 'Roles y permisos', to: '/roles', icon: ShieldCheck, permission: 'roles.view' },
]
