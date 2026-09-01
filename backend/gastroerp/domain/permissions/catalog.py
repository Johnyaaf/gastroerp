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

Módulo 03:
- Incremento 1: turnos de caja, movimientos manuales
  (08_MODULE_03_CAJA_SPEC.md §G). `payments.create`, `payments.void`,
  `payments.void_after_close` y `orders.close` se agregan al catálogo en
  este incremento (sembrados igual, sin caso de uso real todavía) pero
  ningún endpoint los exige hasta el Incremento 2.
- Incremento 2 (parcial — CRUD de cash_registers): `cash_registers.view`/
  `.manage` (08_MODULE_03_CAJA_SPEC.md v1.2 §G, gap real encontrado al
  cerrar el Incremento 1 — sin esto no existía ninguna vía de crear una
  caja real).

Módulo 04:
- Incremento 1: `units_of_measure`, `ingredients` (10_MODULE_04_SPEC.md §F).
  Los 9 códigos del catálogo propuesto se siembran ahora (mismo criterio ya
  usado en Módulo 03: sembrar el catálogo completo aunque el caso de uso
  llegue después), pero el preset por rol de `recipes.*`/`inventory.*`/
  `inventory_counts.manage` queda sin cerrar — la spec no lo definía, y no
  hay endpoint real que los exija todavía.
- Incremento 2: `recipes`/`recipe_items` (10_MODULE_04_SPEC.md v1.2 §F,
  preset ya confirmado). Cierra el gap de `recipes.view`/`.manage` dejado
  abierto en el Incremento 1: GERENTE/BODEGA `.manage`,
  CAJERO/GARZÓN/COCINA solo `.view` — mismo nivel que
  `ingredients.*`/`units_of_measure.*`. `inventory.*`/`inventory_counts.manage`
  siguen sin preset no-ADMIN: su caso de uso real llega en los
  Incrementos 3/4, no en este.
- Incremento 3 (10_MODULE_04_SPEC.md v1.3 §E.1/§E.3, §O punto 1): consumo
  real de inventario en `send_to_kitchen` + reversión en `cancel_item`
  (Módulo 02). Ningún código nuevo — solo se amplía el alcance de
  `order_items.cancel_in_progress` (ya existente desde Módulo 02
  Incremento 1) para cubrir `recibido` en adelante, no solo
  `en_preparacion`/`listo`. `inventory.view`/`inventory.adjust`/
  `inventory_counts.manage` SIGUEN sin preset no-ADMIN: este incremento
  escribe `inventory_movements` únicamente desde `send_to_kitchen`/
  `cancel_item` (ya cubiertos por `order_items.manage`/`.cancel_in_progress`),
  no agrega ningún endpoint propio de `inventory_movements` que los exija.
- Incremento 4 (10_MODULE_04_SPEC.md v1.5 §K.4): `GET /ingredients/{id}
  /stocks` y `GET /inventory-movements`, primeros endpoints reales que
  exigen `inventory.view` — cierra ese gap para GERENTE/BODEGA (§F,
  "todos los .manage/.view de este módulo", CERRADO), agregado a
  `_OPERATIONAL_MANAGE_PERMISSIONS`/`_INVENTORY_MANAGE_PERMISSIONS`. NO se
  agregó a `_OPERATIONAL_VIEW_PERMISSIONS` (CAJERO/GARZON/COCINA): §F solo
  nombra "ingredients, units_of_measure, recipes" para esos 3 roles al
  hablar de `.view`, sin mencionar `inventory` — ambigüedad real del
  texto, resuelta con el default más restrictivo (denegado) en vez de
  asumir; ver informe de entrega. `inventory.adjust`/`inventory_counts.manage`
  siguen sin preset no-ADMIN — sin endpoint que los exija todavía
  (categoría B, fuera de alcance de este incremento).
- Incremento 5 (10_MODULE_04_SPEC.md v1.7 §E.7, §K.6): sin códigos nuevos,
  solo cambios de lógica de aplicación y de shape de respuesta.

Módulo 05 (Compras/Proveedores):
- Incremento 1 (12_MODULE_05_SPEC.md v1.0 §G): `suppliers`, `purchase_orders`
  (CRUD + estados borrador/enviada/cancelada, sin recepción todavía). Los 7
  códigos del catálogo se siembran completos desde ahora (mismo criterio ya
  usado en Módulos 03/04: catálogo completo aunque el caso de uso de
  `purchases.*`/`purchases.return` llegue en los Incrementos 2/3) — preset
  YA CERRADO en la spec (a diferencia de Módulo 04 Incremento 1): ADMIN y
  GERENTE los 7, BODEGA los 7 (dueño operativo natural del ciclo de
  compra, mismo criterio que Inventario), CAJERO/GARZÓN/COCINA ninguno, ni
  siquiera `.view` — mismo default restrictivo que `inventory.view`.

Módulo 06 (Reportes):
- Incremento 1 (14_MODULE_06_SPEC.md v1.0 §G): `reports.view.sales`,
  `reports.view.profitability`, `reports.view.inventory` — sembrados ahora
  aunque no exista todavía ningún endpoint `/reports` (Incrementos 2/3,
  mismo criterio que Módulos 03/04/05). Preset ya cerrado en la spec: ADMIN
  y GERENTE los 3, BODEGA solo `reports.view.inventory` (coherente con ser
  dueño operativo del inventario, sin necesidad de ver rentabilidad
  financiera), CAJERO/GARZÓN/COCINA ninguno.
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
        "Agregar ítems a una orden y cancelarlos desde nuevo (sin consumo de inventario)",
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
        "Cancelar un ítem desde recibido en adelante — ya consumió inventario real "
        "(exclusivo GERENTE/ADMIN, con motivo; ampliado en Módulo 04 Incremento 3, "
        "antes solo en_preparacion/listo)",
    ),
    # --- Módulo 03, Incremento 1: turnos de caja, movimientos manuales ---
    PermissionDef("cash_sessions.open", "caja.cash_sessions", "Abrir turno de caja"),
    PermissionDef(
        "cash_sessions.close", "caja.cash_sessions", "Cerrar turno de caja (con arqueo)"
    ),
    PermissionDef("cash_sessions.view", "caja.cash_sessions", "Ver turnos y su historial"),
    PermissionDef(
        "cash_sessions.manage_movements",
        "caja.cash_sessions",
        "Registrar ingresos/egresos/retiros manuales",
    ),
    # payments.*/orders.close: sembrados en este incremento (§G), sin caso de
    # uso real hasta el Incremento 2.
    PermissionDef("payments.create", "caja.payments", "Registrar un pago contra una orden"),
    PermissionDef(
        "payments.void",
        "caja.payments",
        "Anular un pago de una orden que todavía no está cerrada",
    ),
    PermissionDef(
        "payments.void_after_close",
        "caja.payments",
        "Anular un pago de una orden ya cerrada (reabre la orden a servida, exclusivo ADMIN)",
    ),
    PermissionDef("orders.close", "caja.payments", "Cerrar una orden (servida -> cerrada)"),
    # --- Módulo 03, Incremento 2 (parcial): CRUD de cash_registers -------
    PermissionDef(
        "cash_registers.view", "caja.cash_registers", "Ver cajas configuradas de un local"
    ),
    PermissionDef(
        "cash_registers.manage",
        "caja.cash_registers",
        "Crear, editar y desactivar cajas",
    ),
    # --- Módulo 04, Incremento 1: units_of_measure, ingredients ----------
    # 10_MODULE_04_SPEC.md §F sembraba el catálogo completo de 9 códigos
    # aunque solo 4 tienen caso de uso real en este incremento (mismo
    # criterio ya usado en Módulo 03 Incremento 1 con payments.*/orders.close).
    # recipes.*/inventory.*/inventory_counts.manage quedan en el catálogo
    # (ADMIN los recibe automático vía _ALL_PERMISSION_CODES) pero SIN
    # asignación a ningún otro rol todavía — no hay endpoint real que los
    # exija hasta los Incrementos 2/3, y el preset de esos roles para esas
    # acciones no está cerrado en la spec (a diferencia de payments.*, que
    # sí tenía su preset ya definido en 08_MODULE_03_CAJA_SPEC.md §G).
    PermissionDef(
        "ingredients.view", "inventory.ingredients", "Ver ingredientes de un local"
    ),
    PermissionDef(
        "ingredients.manage",
        "inventory.ingredients",
        "Crear, editar y desactivar ingredientes",
    ),
    PermissionDef(
        "units_of_measure.view", "inventory.units_of_measure", "Ver unidades de medida"
    ),
    PermissionDef(
        "units_of_measure.manage",
        "inventory.units_of_measure",
        "Crear, editar y desactivar unidades de medida",
    ),
    PermissionDef("recipes.view", "inventory.recipes", "Ver recetas de productos"),
    PermissionDef(
        "recipes.manage", "inventory.recipes", "Crear nuevas versiones de recetas"
    ),
    PermissionDef("inventory.view", "inventory.movements", "Ver movimientos de inventario"),
    PermissionDef(
        "inventory.adjust",
        "inventory.movements",
        "Registrar ajustes manuales de stock (acción sensible)",
    ),
    PermissionDef(
        "inventory_counts.manage", "inventory.counts", "Registrar conteos físicos de inventario"
    ),
    # --- Módulo 05, Incremento 1: suppliers, purchase_orders --------------
    # 12_MODULE_05_SPEC.md v1.0 §G: 7 códigos sembrados completos aunque
    # `purchases.*`/`purchases.return` no tienen endpoint real hasta los
    # Incrementos 2/3 (mismo criterio ya usado en Módulos 03/04).
    PermissionDef("suppliers.view", "purchasing.suppliers", "Ver proveedores de la empresa"),
    PermissionDef(
        "suppliers.manage", "purchasing.suppliers", "Crear, editar y desactivar proveedores"
    ),
    PermissionDef(
        "purchase_orders.view", "purchasing.purchase_orders", "Ver órdenes de compra de un local"
    ),
    PermissionDef(
        "purchase_orders.manage",
        "purchasing.purchase_orders",
        "Crear, editar, enviar y cancelar órdenes de compra",
    ),
    PermissionDef("purchases.view", "purchasing.purchases", "Ver recepciones de compras"),
    PermissionDef(
        "purchases.manage", "purchasing.purchases", "Registrar recepciones de compras"
    ),
    PermissionDef(
        "purchases.return",
        "purchasing.purchases",
        "Registrar una devolución a proveedor (acción sensible, revierte stock ya recibido)",
    ),
    # --- Módulo 06, Incremento 1: reportes ----------------------------------
    # 14_MODULE_06_SPEC.md §G: 3 códigos sembrados ahora aunque no exista
    # todavía ningún endpoint de /reports (Incrementos 2/3, mismo criterio ya
    # usado en Módulos 03/04/05). Preset ya cerrado en la spec.
    PermissionDef("reports.view.sales", "reports.sales", "Ver reporte de ventas"),
    PermissionDef(
        "reports.view.profitability", "reports.profitability", "Ver reporte de rentabilidad y food cost"
    ),
    PermissionDef("reports.view.inventory", "reports.inventory", "Ver reporte de mermas de inventario"),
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
    "ingredients.view",
    "units_of_measure.view",
    "recipes.view",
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
    "ingredients.view",
    "ingredients.manage",
    "units_of_measure.view",
    "units_of_measure.manage",
    "recipes.view",
    "recipes.manage",
    # inventory.view (Incremento 4, v1.5 §K.4): "Todos los .manage/.view de
    # este módulo" para GERENTE (§F, CERRADO) — primer endpoint real que lo
    # exige (GET /ingredients/{id}/stocks, GET /inventory-movements). No es
    # parte de _OPERATIONAL_VIEW_PERMISSIONS (compartida con CAJERO/GARZON/
    # COCINA): §F solo enumera "ingredients, units_of_measure, recipes"
    # para esos 3 roles, sin nombrar `inventory` — se interpreta como que
    # NO lo reciben (default restrictivo ante la ambigüedad del texto, ver
    # informe de entrega del Incremento 4).
    "inventory.view",
)

# Módulo 04 §F (Incremento 1: ingredients.manage/units_of_measure.manage;
# Incremento 2: recipes.manage; Incremento 4: inventory.view — mismo
# criterio que arriba, GERENTE y BODEGA administran/ven todo este módulo,
# CAJERO/GARZON/COCINA solo consultan ingredients/units_of_measure/recipes).
# BODEGA es el rol operativo dueño del inventario, mismo nivel que GERENTE
# para todo este módulo. Los códigos que NO están ya en
# _OPERATIONAL_VIEW_PERMISSIONS (evita duplicar el código en la tupla).
_INVENTORY_MANAGE_PERMISSIONS = (
    "ingredients.manage",
    "units_of_measure.manage",
    "recipes.manage",
    "inventory.view",
)

# Módulo 05 §G: los 7 códigos de suppliers/purchase_orders/purchases, para
# ADMIN, GERENTE y BODEGA (preset ya cerrado en la spec, a diferencia del
# Módulo 04 Incremento 1). CAJERO/GARZÓN/COCINA: ninguno de los 7, ni
# siquiera `.view` — no aparecen en ninguna tupla de preset de este módulo.
_PURCHASING_ALL_PERMISSIONS = (
    "suppliers.view",
    "suppliers.manage",
    "purchase_orders.view",
    "purchase_orders.manage",
    "purchases.view",
    "purchases.manage",
    "purchases.return",
)

# Módulo 06 §G: los 3 códigos de reportes, para ADMIN y GERENTE (preset ya
# cerrado en la spec). BODEGA solo `reports.view.inventory` (dueño operativo
# del inventario, sin necesidad de ver rentabilidad financiera — ver
# `_REPORTS_BODEGA_PERMISSIONS` abajo). CAJERO/GARZÓN/COCINA: ninguno.
_REPORTS_ALL_PERMISSIONS = (
    "reports.view.sales",
    "reports.view.profitability",
    "reports.view.inventory",
)

_REPORTS_BODEGA_PERMISSIONS = ("reports.view.inventory",)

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

# Módulo 03 §G: los 4 códigos de turnos de caja, para ADMIN y GERENTE.
_CASH_SESSIONS_ALL_PERMISSIONS = (
    "cash_sessions.open",
    "cash_sessions.close",
    "cash_sessions.view",
    "cash_sessions.manage_movements",
)

# GERENTE (§G): los 9 permisos de Caja restantes (de los 10 totales) — sin
# `payments.void_after_close` (exclusivo ADMIN, decisión explícita del
# Product Owner, distinta al resto de anulaciones sensibles del sistema).
_CAJA_GERENTE_PERMISSIONS = (
    "cash_registers.view",
    "cash_registers.manage",
    *_CASH_SESSIONS_ALL_PERMISSIONS,
    "payments.create",
    "payments.void",
    "orders.close",
)

# CAJERO (§G): ve cajas (sin crearlas/editarlas), abre/cierra turno,
# gestiona movimientos, cobra y cierra órdenes — sin ningún permiso de
# anulación de pago, sin `cash_registers.manage`.
_CAJA_CAJERO_PERMISSIONS = (
    "cash_registers.view",
    *_CASH_SESSIONS_ALL_PERMISSIONS,
    "payments.create",
    "orders.close",
)

# GARZÓN (§G, confirmado): cobra y cierra igual que CAJERO (D5), pero no
# abre/cierra turno ni gestiona movimientos manuales — sigue siendo un rol
# conceptualmente distinto al de CAJERO aunque comparta la capacidad de
# cobrar. Solo lectura de turnos (`cash_sessions.view`).
_CAJA_GARZON_PERMISSIONS = (
    "cash_sessions.view",
    "payments.create",
    "orders.close",
)

# Preset por rol (04_MODULE_01_SPEC.md §I, 06_MODULE_02_SPEC.md §G,
# 08_MODULE_03_CAJA_SPEC.md §G). COCINA/BODEGA: ningún permiso de Caja.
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
        *_CAJA_GERENTE_PERMISSIONS,
        *_PURCHASING_ALL_PERMISSIONS,
        *_REPORTS_ALL_PERMISSIONS,
    ),
    "CAJERO": (
        *_OPERATIONAL_VIEW_PERMISSIONS,
        *_ORDERS_FRONT_OF_HOUSE_PERMISSIONS,
        *_CAJA_CAJERO_PERMISSIONS,
    ),
    "GARZON": (
        *_OPERATIONAL_VIEW_PERMISSIONS,
        *_ORDERS_FRONT_OF_HOUSE_PERMISSIONS,
        *_CAJA_GARZON_PERMISSIONS,
    ),
    "COCINA": (*_OPERATIONAL_VIEW_PERMISSIONS, *_ORDERS_KITCHEN_PERMISSIONS),
    "BODEGA": (
        *_OPERATIONAL_VIEW_PERMISSIONS,
        *_INVENTORY_MANAGE_PERMISSIONS,
        *_PURCHASING_ALL_PERMISSIONS,
        *_REPORTS_BODEGA_PERMISSIONS,
    ),
}
