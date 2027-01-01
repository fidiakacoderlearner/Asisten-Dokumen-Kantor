"""Application configuration. Environment variables from docs."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core
    DATABASE_URL: str = ""
    TEST_DATABASE_URL: str = ""
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    LLM_MODEL: str = "gemini-3.1-flash-lite"
    GOOGLE_API_KEY: str = "placeholder_key"

    # Demo account passwords (never commit real values)
    DEMO_ADMIN_PASSWORD: str = ""
    DEMO_FINANCE_PASSWORD: str = ""
    DEMO_EMPLOYEE_PASSWORD: str = ""

    # Project path
    BASE_DIR: Path = Path(__file__).resolve().parent.parent

    def require_database_url(self) -> str:
        """Return DATABASE_URL or fail with a clear error when it is missing."""
        if not self.DATABASE_URL or not self.DATABASE_URL.strip():
            raise RuntimeError(
                "DATABASE_URL is not set. Add a Neon PostgreSQL URL "
                "(postgresql+psycopg://...?sslmode=require) to .env or the environment."
            )
        return self.DATABASE_URL

    def require_jwt_secret(self) -> str:
        """Return JWT_SECRET or fail clearly when it is missing."""
        if not self.JWT_SECRET or not self.JWT_SECRET.strip():
            raise RuntimeError("JWT_SECRET is not set in .env or the environment.")
        return self.JWT_SECRET

    def require_test_database_url(self) -> str:
        """Return TEST_DATABASE_URL or fail clearly when it is missing."""
        if not self.TEST_DATABASE_URL or not self.TEST_DATABASE_URL.strip():
            raise RuntimeError(
                "TEST_DATABASE_URL is not set. Tests require a separate PostgreSQL "
                "database/branch (never the main DATABASE_URL)."
            )
        return self.TEST_DATABASE_URL

    def require_demo_passwords(self) -> dict[str, str]:
        """Return demo passwords from environment variables or fail clearly."""
        passwords = {
            "admin": self.DEMO_ADMIN_PASSWORD,
            "finance_manager": self.DEMO_FINANCE_PASSWORD,
            "employee": self.DEMO_EMPLOYEE_PASSWORD,
        }
        missing = [role for role, value in passwords.items() if not value or not value.strip()]
        if missing:
            raise RuntimeError(
                "Missing demo password environment variables for roles: "
                + ", ".join(missing)
                + ". Set DEMO_ADMIN_PASSWORD, DEMO_FINANCE_PASSWORD, DEMO_EMPLOYEE_PASSWORD."
            )
        return passwords


settings = Settings()
