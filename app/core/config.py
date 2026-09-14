import os
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()


def _is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def normalize_database_url(raw_url: str) -> str:
    """Normaliza postgres:// / postgresql:// para postgresql+asyncpg://."""
    normalized = raw_url.strip().strip('"').strip("'")
    if normalized.startswith("postgres://"):
        normalized = "postgresql+asyncpg://" + normalized[len("postgres://") :]
    elif normalized.startswith("postgresql://") and "+asyncpg" not in normalized.split("://", 1)[0]:
        normalized = "postgresql+asyncpg://" + normalized[len("postgresql://") :]

    # asyncpg nao aceita ssl/sslmode na query string — SSL vai via connect_args em session.py
    if "?" in normalized:
        base, _, query = normalized.partition("?")
        keep = [
            part
            for part in query.split("&")
            if part and not part.lower().startswith("ssl=") and not part.lower().startswith("sslmode=")
        ]
        normalized = f"{base}?{'&'.join(keep)}" if keep else base

    return normalized


def database_host(url: str) -> str | None:
    try:
        return urlparse(url.replace("postgresql+asyncpg", "postgresql")).hostname
    except Exception:
        return None


def db_ssl_required(url: str) -> bool:
    """SSL para hosts managed; localhost/Docker e hostname interno do Render ficam sem TLS."""
    if _is_truthy(os.getenv("DB_SSL_REQUIRE")):
        return True
    if not (_is_truthy(os.getenv("RENDER")) or _is_truthy(os.getenv("DB_SSL"))):
        return False

    host = (database_host(url) or "").lower().strip("[]")
    if not host or host in {"localhost", "127.0.0.1", "::1", "postgres", "db"}:
        return False
    # Hostname interno do Render Postgres (sem sufixo .oregon-postgres.render.com)
    if host.startswith("dpg-") and "." not in host:
        return False
    return True


DATABASE_URL = normalize_database_url(
    os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/public_data",
    )
)

# Opcional: habilita DELETE /news/{id} quando definido (header X-API-Key deve coincidir).
NEWS_DELETE_API_KEY: str | None = os.getenv("NEWS_DELETE_API_KEY") or None
