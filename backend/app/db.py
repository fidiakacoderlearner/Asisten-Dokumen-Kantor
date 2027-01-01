"""Database engine and session factory (Neon PostgreSQL via DATABASE_URL)."""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings


@lru_cache(maxsize=1)
def get_engine():
    """Create the engine lazily so imports do not fail before env is validated."""
    return create_engine(settings.require_database_url(), pool_pre_ping=True)


def get_sessionmaker():
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


# Convenience lazy access used by scripts.
class _SessionLocalProxy:
    def __call__(self):
        return get_sessionmaker()()


SessionLocal = _SessionLocalProxy()



def get_db():
    """FastAPI dependency yielding a database session."""
    db = get_sessionmaker()()
    try:
        yield db
    finally:
        db.close()
