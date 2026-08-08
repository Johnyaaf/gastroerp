"""
Catálogo de permisos del Incremento 1 (Módulo 01: auth, usuarios, roles).

No existía un catálogo de códigos de permiso en la documentación (solo una
matriz de acciones por rol en 04_MODULE_01_SPEC.md §I). Este archivo es la
traducción directa de esa matriz a códigos concretos, restringida a las
entidades que este incremento realmente construye (usuarios y roles/permisos).
No se agregan permisos para productos, categorías, mesas, etc. porque esos
módulos no se implementan todavía (ver alcance excluido de la autorización).

Cuando se implemente el siguiente módulo, su propio catálogo se agrega aquí
siguiendo el mismo patrón — nunca se hardcodean permisos sueltos en los
endpoints.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    code: str
    modulo: str
    descripcion: str


PERMISSIONS_CATALOG: tuple[PermissionDef, ...] = (
    PermissionDef("users.view", "core.users", "Ver usuarios de la empresa"),
    PermissionDef("users.create", "core.users", "Crear usuarios"),
    PermissionDef("users.edit", "core.users", "Editar usuarios (roles y locales asignados)"),
    PermissionDef("users.deactivate", "core.users", "Desactivar usuarios"),
    PermissionDef("users.reset_password", "core.users", "Resetear contraseña de usuarios"),
    PermissionDef("roles.view", "core.roles", "Ver roles y su matriz de permisos"),
    PermissionDef(
        "roles.manage_permissions", "core.roles", "Editar la matriz de permisos por rol"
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

# Preset por rol (04_MODULE_01_SPEC.md §I): ADMIN y GERENTE gestionan usuarios;
# solo ADMIN edita la matriz de permisos. El resto de los roles no tiene
# permisos en este catálogo porque no administran usuarios ni roles.
ROLE_PERMISSION_PRESETS: dict[str, tuple[str, ...]] = {
    "ADMIN": _ALL_PERMISSION_CODES,
    "GERENTE": (
        "users.view",
        "users.create",
        "users.edit",
        "users.deactivate",
        "users.reset_password",
        "roles.view",
    ),
    "CAJERO": (),
    "GARZON": (),
    "COCINA": (),
    "BODEGA": (),
}
