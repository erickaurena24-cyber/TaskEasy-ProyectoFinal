"""Configuracion del microservicio asistente IA (lee variables desde .env / entorno)."""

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

    # --- PostgreSQL (BD taskeasy_ia; aun sin tablas) ---
    postgres_user: str
    postgres_password: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db_ia: str = "taskeasy_ia"

    # --- JWT (compartido con el resto de microservicios) ---
    jwt_secret: str
    jwt_algorithm: str = "HS256"

    # --- Proveedor de IA (API compatible con OpenAI chat/completions) ---
    ia_api_key: str = ""
    ia_base_url: str = "https://api.openai.com/v1"
    ia_model: str = "gpt-4o-mini"
    ia_timeout_seconds: float = 20.0

    # --- Otros servicios / cache ---
    tareas_url: str = "http://tareas:8002"
    cache_ttl_seconds: int = 300

    @property
    def database_url(self) -> str:
        """URL SQLAlchemy para la base de datos del servicio de IA."""
        credenciales = f"{quote_plus(self.postgres_user)}:{quote_plus(self.postgres_password)}"
        return (
            f"postgresql+psycopg2://{credenciales}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db_ia}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la configuracion cacheada del servicio."""
    return Settings()
