"""
Errores de dominio compartidos entre casos de uso de application/.

Estas excepciones no dependen de FastAPI (regla de 02_ARCHITECTURE.md §1.2:
"los casos de uso no deben depender directamente de FastAPI"). La capa api/
las captura y traduce a códigos HTTP.
"""


class DomainError(Exception):
    """Base de todos los errores de dominio."""


class NotFoundError(DomainError):
    """
    Recurso inexistente, o perteneciente a otra empresa (política de
    aislamiento multi-tenant: nunca 403, siempre 404, para no confirmar la
    existencia de un recurso ajeno).
    """


class ForbiddenError(DomainError):
    """
    El recurso existe y es de la misma empresa, pero el usuario autenticado
    no tiene el permiso o alcance (locales) requerido para operarlo.
    """


class ValidationError(DomainError):
    """Violación de una regla de negocio (no un error de esquema Pydantic)."""


class ConflictError(DomainError):
    """
    Un segundo intento concurrente sobre un agregado compartido (mesa, ítem
    de orden) perdió la carrera contra una escritura condicional
    (`UPDATE ... WHERE estado = X`). El recurso existe y el usuario tiene
    permiso, pero el estado ya cambió bajo sus pies — nunca se sobrescribe
    silenciosamente (02_ARCHITECTURE.md §5.2, 06_MODULE_02_SPEC.md §F.1).
    """


class AuthenticationError(DomainError):
    """Credenciales inválidas, token inválido/expirado, o cuenta desactivada."""


class RateLimitedError(DomainError):
    """Demasiados intentos fallidos de login en la ventana de tiempo."""
