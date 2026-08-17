/**
 * Espejo del catálogo real de permisos
 * (backend/gastroerp/domain/permissions/catalog.py::PERMISSIONS_CATALOG),
 * necesario porque no existe un endpoint que exponga el catálogo completo
 * con descripciones — `GET /roles/{id}/permissions` solo devuelve los
 * códigos que un rol YA tiene, nunca el universo completo de códigos
 * posibles ni sus descripciones/agrupación. Si el catálogo del backend
 * cambia, este archivo debe actualizarse a mano (mismo patrón que
 * `lib/rut.ts` con el algoritmo de dígito verificador).
 *
 * 24 códigos reales verificados contra el catálogo vivo — el conteo de "22
 * permisos" y la cita "04_MODULE_01_SPEC.md §N.1" de
 * 05_FRONTEND_MODULE_01_SPEC.md §2.6 están desactualizados: esa sección no
 * existe en 04_MODULE_01_SPEC.md (el contenido real más cercano es "§I.
 * Permisos (matriz resumen)", una tabla por función, no una enumeración de
 * códigos).
 *
 * +7 códigos del Módulo 02 (`orders.*`, `order_items.*`), agregados en el
 * Bloque 2 del frontend POS — labels copiados literalmente de
 * `backend/gastroerp/domain/permissions/catalog.py` (grupos `pos.orders` /
 * `pos.order_items`). 31 códigos en total.
 */
export interface PermissionDef {
  code: string
  label: string
  group: string
}

export const PERMISSIONS_CATALOG: PermissionDef[] = [
  { code: 'users.view', label: 'Ver usuarios de la empresa', group: 'Usuarios' },
  { code: 'users.create', label: 'Crear usuarios', group: 'Usuarios' },
  { code: 'users.edit', label: 'Editar usuarios (roles y locales asignados)', group: 'Usuarios' },
  { code: 'users.deactivate', label: 'Desactivar usuarios', group: 'Usuarios' },
  { code: 'users.reset_password', label: 'Resetear contraseña de usuarios', group: 'Usuarios' },
  { code: 'roles.view', label: 'Ver roles y su matriz de permisos', group: 'Roles y permisos' },
  {
    code: 'roles.manage_permissions',
    label: 'Editar la matriz de permisos por rol',
    group: 'Roles y permisos',
  },
  { code: 'company.manage', label: 'Ver y editar los datos de la empresa', group: 'Empresa' },
  { code: 'locations.view', label: 'Ver locales de la empresa', group: 'Locales' },
  { code: 'locations.manage', label: 'Crear, editar y desactivar locales', group: 'Locales' },
  { code: 'categories.view', label: 'Ver categorías de productos', group: 'Categorías' },
  { code: 'categories.manage', label: 'Crear, editar y desactivar categorías', group: 'Categorías' },
  { code: 'tables.view', label: 'Ver mesas de un local', group: 'Mesas' },
  { code: 'tables.manage', label: 'Crear, editar y desactivar mesas', group: 'Mesas' },
  { code: 'kitchen_stations.view', label: 'Ver estaciones de cocina', group: 'Estaciones de cocina' },
  {
    code: 'kitchen_stations.manage',
    label: 'Crear y editar estaciones de cocina',
    group: 'Estaciones de cocina',
  },
  {
    code: 'payment_methods.view',
    label: 'Ver medios de pago de la empresa',
    group: 'Medios de pago y terminales',
  },
  {
    code: 'payment_methods.manage',
    label: 'Crear, editar y desactivar medios de pago',
    group: 'Medios de pago y terminales',
  },
  { code: 'pos_terminals.view', label: 'Ver terminales de cobro', group: 'Medios de pago y terminales' },
  {
    code: 'pos_terminals.manage',
    label: 'Crear, editar y desactivar terminales de cobro',
    group: 'Medios de pago y terminales',
  },
  { code: 'products.view', label: 'Ver productos, variantes y sus modificadores', group: 'Productos' },
  {
    code: 'products.manage',
    label: 'Crear, editar, activar/desactivar productos, variantes y sus modificadores asociados',
    group: 'Productos',
  },
  {
    code: 'modifier_groups.view',
    label: 'Ver grupos de modificadores',
    group: 'Grupos de modificadores',
  },
  {
    code: 'modifier_groups.manage',
    label: 'Crear, editar y desactivar grupos de modificadores y sus modificadores',
    group: 'Grupos de modificadores',
  },
  { code: 'orders.create', label: 'Crear una orden (mesa o mostrador)', group: 'Órdenes' },
  { code: 'orders.view', label: 'Ver órdenes de la empresa/local', group: 'Órdenes' },
  { code: 'orders.cancel', label: 'Anular una orden completa', group: 'Órdenes' },
  {
    code: 'order_items.manage',
    label: 'Agregar ítems a una orden y cancelarlos desde nuevo/recibido',
    group: 'Ítems de orden',
  },
  {
    code: 'order_items.update_kitchen_status',
    label: 'Transicionar un ítem entre recibido, en preparación y listo',
    group: 'Ítems de orden',
  },
  { code: 'order_items.deliver', label: 'Marcar un ítem como entregado', group: 'Ítems de orden' },
  {
    code: 'order_items.cancel_in_progress',
    label: 'Cancelar un ítem en en preparación o listo (exclusivo GERENTE/ADMIN, con motivo)',
    group: 'Ítems de orden',
  },
]

export interface PermissionGroup {
  group: string
  permissions: PermissionDef[]
}

export function groupPermissions(catalog: PermissionDef[] = PERMISSIONS_CATALOG): PermissionGroup[] {
  const groups: PermissionGroup[] = []
  for (const permission of catalog) {
    let group = groups.find((g) => g.group === permission.group)
    if (!group) {
      group = { group: permission.group, permissions: [] }
      groups.push(group)
    }
    group.permissions.push(permission)
  }
  return groups
}
