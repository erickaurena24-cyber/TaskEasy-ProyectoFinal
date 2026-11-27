"""Configuracion del microservicio de tareas (lee variables desde .env / entorno)."""

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes de la aplicacion; los secretos son obligatorios y vienen del entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- PostgreSQL ---
    postgres_user: str
    postgres_password: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db_tareas: str = "taskeasy_tareas"

    # --- JWT (compartido con el resto de microservicios) ---
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # --- Otros servicios ---
    usuarios_url: str = "http://usuarios:8001"

    @property
    def database_url(self) -> str:
        """URL SQLAlchemy para la base de datos del servicio de tareas."""
        credenciales = f"{quote_plus(self.postgres_user)}:{quote_plus(self.postgres_password)}"
        return (
            f"postgresql+psycopg2://{credenciales}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db_tareas}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la configuracion cacheada del servicio."""
    return Settings()
