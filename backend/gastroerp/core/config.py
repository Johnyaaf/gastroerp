"""
Configuración central de GastroERP.

Toda variable de entorno del sistema se lee UNA sola vez aquí, vía
pydantic-settings, y se inyecta donde se necesite. Ningún otro módulo debe
leer os.environ directamente — evita configuración dispersa e inconsistente.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Base de datos
    database_url: str

    # JWT
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    # Entorno
    environment: str = "development"

    # CORS: whitelist explícita por variable de entorno, nunca "*" en
    # producción (autorización Incremento 1). Vacía por defecto — sin
    # orígenes hardcodeados; se completa según quién vaya a consumir la API
    # (ej. la futura PWA) en cada entorno.
    cors_allowed_origins: str = ""

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """
    Se cachea con lru_cache para no releer el .env en cada request.
    Si en tests se necesita otra configuración, se debe limpiar el cache
    explícitamente (get_settings.cache_clear()), nunca mutar el objeto.
    """
    return Settings()
