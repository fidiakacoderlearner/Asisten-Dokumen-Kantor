"""Seed demo accounts into the database using environment variables.

Reads DEMO_ADMIN_PASSWORD, DEMO_FINANCE_PASSWORD, and DEMO_EMPLOYEE_PASSWORD
from settings. If an account already exists, its password is updated.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select

# Ensure the `app` package is importable when running from the repo root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.auth import hash_password
from app.config import settings
from app.db import SessionLocal
from app.models.user import User


def seed():
    """Main seeding logic."""
    passwords = settings.require_demo_passwords()
    db = SessionLocal()
    try:
        for username, password in passwords.items():
            # Username in our demo set is the same as the role.
            role = username
            existing = db.scalar(select(User).where(User.username == username))
            
            hashed = hash_password(password)
            if existing:
                print(f"Updating password for existing user: {username}")
                existing.password_hash = hashed
                existing.role = role
            else:
                print(f"Creating demo user: {username} (role: {role})")
                new_user = User(
                    username=username,
                    password_hash=hashed,
                    role=role,
                )
                db.add(new_user)
        db.commit()
        print("Seeding completed successfully.")
    except Exception as exc:
        db.rollback()
        print(f"Seeding failed: {exc}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    seed()
