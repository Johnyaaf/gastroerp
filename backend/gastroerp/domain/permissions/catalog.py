"""
Catálogo de permisos, versionado por incremento de desarrollo (decisión del
Product Owner: los permisos se derivan de la matriz correspondiente de cada
spec de módulo, quedan documentados aquí y cubiertos por tests — no se
hardcodean permisos sueltos en los endpoints).

Módulo 01:
- Incremento 1: auth, usuarios, roles/permisos.
- Incremento 2: empresa, locales, categorías, mesas, estaciones de cocina,
  medios de pago, terminales.
- Incremento 3: productos, variantes, grupos de modificadores, modificadores.

Módulo 02:
- Incremento 1: órdenes, ítems de orden (06_MODULE_02_SPEC.md §G).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    code: str
    modulo: str
    descripcion: str


PERMISSIONS_CATALOG: tuple[PermissionDef, ...] = (
    # --- Incremento 1: auth, usuarios, roles ---------------------------
    PermissionDef("users.view", "core.users", "Ver usuarios de la empresa"),
    PermissionDef("users.create", "core.users", "Crear usuarios"),
    PermissionDef("users.edit", "core.users", "Editar usuarios (roles y locales asignados)"),
    PermissionDef("users.deactivate", "core.users", "Desactivar usuarios"),
    PermissionDef("users.reset_password", "core.users", "Resetear contraseña de usuarios"),
    PermissionDef("roles.view", "core.roles", "Ver roles y su matriz de permisos"),
    PermissionDef(
        "roles.manage_permissions", "core.roles", "Editar la matriz de permisos por rol"
    ),
    # --- Incremento 2: empresa, locales, catálogos operativos -----------
    PermissionDef("company.manage", "core.company", "Ver y editar los datos de la empresa"),
    PermissionDef("locations.view", "core.locations", "Ver locales de la empresa"),
    PermissionDef(
        "locations.manage", "core.locations", "Crear, editar y desactivar locales"
    ),
    PermissionDef("categories.view", "core.categories", "Ver categorías de productos"),
    PermissionDef(
        "categories.manage", "core.categories", "Crear, editar y desactivar categorías"
    ),
    PermissionDef("tables.view", "core.tables", "Ver mesas de un local"),
    PermissionDef("tables.manage", "core.tables", "Crear, editar y desactivar mesas"),
    PermissionDef(
        "kitchen_stations.view", "core.kitchen_stations", "Ver estaciones de cocina"
    ),
    PermissionDef(
        "kitchen_stations.manage",
        "core.kitchen_stations",
        "Crear y editar estaciones de cocina",
    ),
    PermissionDef(
        "payment_methods.view", "core.payment_methods", "Ver medios de pago de la empresa"
    ),
    PermissionDef(
        "payment_methods.manage",
        "core.payment_methods",
        "Crear, editar y desactivar medios de pago",
    ),
    PermissionDef("pos_terminals.view", "core.payment_methods", "Ver terminales de cobro"),
    PermissionDef(
        "pos_terminals.manage",
        "core.payment_methods",
        "Crear, editar y desactivar terminales de cobro",
    ),
    # --- Incremento 3: productos, variantes, modificadores --------------
    PermissionDef(
        "products.view", "core.products", "Ver productos, variantes y sus modificadores"
    ),
    PermissionDef(
        "products.manage",
        "core.products",
        "Crear, editar, activar/desactivar productos, variantes y sus modificadores asociados",
    ),
    PermissionDef(
        "modifier_groups.view", "core.modifier_groups", "Ver grupos de modificadores"
    ),
    PermissionDef(
        "modifier_groups.manage",
        "core.modifier_groups",
        "Crear, editar y desactivar grupos de modificadores y sus modificadores",
    ),
    # --- Módulo 02, Incremento 1: órdenes, ítems de orden ----------------
    PermissionDef("orders.create", "pos.orders", "Crear una orden (mesa o mostrador)"),
    PermissionDef("orders.view", "pos.orders", "Ver órdenes de la empresa/local"),
    PermissionDef("orders.cancel", "pos.orders", "Anular una orden completa"),
    PermissionDef(
        "order_items.manage",
        "pos.order_items",
        "Agregar ítems a una orden y cancelarlos desde nuevo/recibido",
    ),
    PermissionDef(
        "order_items.update_kitchen_status",
        "pos.order_items",
        "Transicionar un ítem entre recibido, en_preparacion y listo",
    ),
    PermissionDef(
        "order_items.deliver", "pos.order_items", "Marcar un ítem como entregado"
    ),
    PermissionDef(
        "order_items.cancel_in_progress",
        "pos.order_items",
        "Cancelar un ítem en en_preparacion o listo (exclusivo GERENTE/ADMIN, con motivo)",
    ),
)

PERMISSION_CODES: frozenset[str] = frozenset(p.code for p in PERMISSIONS_CATALOG)

# Roles del sistema (catálogo sembrado, no se crean roles libremente en este incremento).
SYSTEM_ROLES: tuple[tuple[str, str], ...] = (
    ("ADMIN", "Administrador"),
    ("GERENTE", "Gerente"),
    ("CAJERO", "Cajero"),
    ("GARZON", "Garzón"),
    ("COCINA", "Cocina"),
    ("BODEGA", "Bodega"),
)

_ALL_PERMISSION_CODES = tuple(p.code for p in PERMISSIONS_CATALOG)

# Permisos de solo-lectura sobre catálogos operativos que 04_MODULE_01_SPEC.md
# §I otorga incluso a los roles operativos (CAJERO/GARZON/COCINA/BODEGA):
# "CRUD categorías/productos/.../mesas/estaciones/medios de pago/terminales:
# ADMIN sí, GERENTE sí, resto solo lectura". `locations` y `company` quedan
# fuera de esta lista porque la matriz no les da ni siquiera lectura.
_OPERATIONAL_VIEW_PERMISSIONS = (
    "categories.view",
    "tables.view",
    "kitchen_stations.view",
    "payment_methods.view",
    "pos_terminals.view",
    "products.view",
    "modifier_groups.view",
)

_OPERATIONAL_MANAGE_PERMISSIONS = (
    "categories.view",
    "categories.manage",
    "tables.view",
    "tables.manage",
    "kitchen_stations.view",
    "kitchen_stations.manage",
    "payment_methods.view",
    "payment_methods.manage",
    "pos_terminals.view",
    "pos_terminals.manage",
    "products.view",
    "products.manage",
    "modifier_groups.view",
    "modifier_groups.manage",
)

# Módulo 02 §G: los 7 códigos de orders/order_items, para ADMIN y GERENTE.
_ORDERS_ALL_PERMISSIONS = (
    "orders.create",
    "orders.view",
    "orders.cancel",
    "order_items.manage",
    "order_items.update_kitchen_status",
    "order_items.deliver",
    "order_items.cancel_in_progress",
)

# CAJERO/GARZÓN (§G): crean órdenes, agregan/cancelan ítems en el tramo
# nuevo/recibido, entregan — sin anular orden ni cancelar en curso.
_ORDERS_FRONT_OF_HOUSE_PERMISSIONS = (
    "orders.create",
    "orders.view",
    "order_items.manage",
    "order_items.deliver",
)

# COCINA (§G): solo transiciona estados de cocina — sin manage, sin deliver,
# sin ningún permiso de cancelación (decisión F + §O).
_ORDERS_KITCHEN_PERMISSIONS = (
    "orders.view",
    "order_items.update_kitchen_status",
)

# Preset por rol (04_MODULE_01_SPEC.md §I, 06_MODULE_02_SPEC.md §G).
ROLE_PERMISSION_PRESETS: dict[str, tuple[str, ...]] = {
    "ADMIN": _ALL_PERMISSION_CODES,
    "GERENTE": (
        "users.view",
        "users.create",
        "users.edit",
        "users.deactivate",
        "users.reset_password",
        "roles.view",
        "locations.view",
        *_OPERATIONAL_MANAGE_PERMISSIONS,
        *_ORDERS_ALL_PERMISSIONS,
    ),
    "CAJERO": (*_OPERATIONAL_VIEW_PERMISSIONS, *_ORDERS_FRONT_OF_HOUSE_PERMISSIONS),
    "GARZON": (*_OPERATIONAL_VIEW_PERMISSIONS, *_ORDERS_FRONT_OF_HOUSE_PERMISSIONS),
    "COCINA": (*_OPERATIONAL_VIEW_PERMISSIONS, *_ORDERS_KITCHEN_PERMISSIONS),
    "BODEGA": _OPERATIONAL_VIEW_PERMISSIONS,
}
