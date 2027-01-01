"""Alembic environment configuration.

This module is used by the `alembic` command to configure the migration
environment. It reads DATABASE_URL from the application settings (which raises
clearly if the variable is missing) or from the ALEMBIC_DATABASE_URL
environment variable (used by the test suite to run migrations against a
separate database).
"""

import os
import sys
from pathlib import Path
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Ensure the `app` package is importable when alembic runs from the repo root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Add your model's MetaData object here for 'autogenerate' support.
from app.models.base import Base
from app.config import settings

target_metadata = Base.metadata


def get_url() -> str:
    """Return the SQLAlchemy URL to use for migrations.

    Priority:
    1. ALEMBIC_DATABASE_URL environment variable (set by the test suite)
    2. TEST_DATABASE_URL environment variable
    3. Settings.DATABASE_URL (which raises RuntimeError if missing)

    Aborts clearly if TEST_DATABASE_URL points to the same database as DATABASE_URL.
    """
    env_url = os.environ.get("ALEMBIC_DATABASE_URL")
    if env_url:
        return env_url
    test_url = os.environ.get("TEST_DATABASE_URL")
    if test_url:
        return test_url
    return settings.require_database_url()


def validate_test_url_not_main_database() -> None:
    """Abort if TEST_DATABASE_URL is missing or identical to DATABASE_URL."""
    test_url = os.environ.get("TEST_DATABASE_URL")
    main_url = settings.DATABASE_URL
    if not test_url or not test_url.strip():
        raise RuntimeError(
            "TEST_DATABASE_URL is not set. Tests require a separate Neon database/branch."
        )
    if test_url == main_url:
        raise RuntimeError(
            "TEST_DATABASE_URL must not be identical to DATABASE_URL (main database)."
        )


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL and not an Engine.
    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we create an Engine and associate a connection with
    the context.
    """
    configuration = config.get_section(config.config_ini_section)
    configuration["sqlalchemy.url"] = get_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    if os.environ.get("ALEMBIC_DATABASE_URL") or os.environ.get("TEST_DATABASE_URL"):
        validate_test_url_not_main_database()
    run_migrations_online()
