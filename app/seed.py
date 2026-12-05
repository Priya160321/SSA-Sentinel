"""
Seed script (spec section 65). Run with: python -m app.seed
Creates the development admin user. Replace its example credentials before
using the app outside local development.
"""
from __future__ import annotations

from app.db.base import SessionLocal
from app.core.settings import get_settings
from app.models import models
from app.models.models import User, UserRole
from app.security.auth import hash_password


def seed():
    settings = get_settings()
    admin_password = settings.seed_admin_password.get_secret_value()
    if not admin_password:
        raise RuntimeError("Set SEED_ADMIN_PASSWORD in the root .env before running the development seed.")
    db = SessionLocal()
    try:
        admin_username = settings.seed_admin_username

        if not db.query(User).filter(User.username == admin_username).first():
            db.add(User(username=admin_username, password_hash=hash_password(admin_password), role=UserRole.ADMIN))
            print(f"Created ADMIN user '{admin_username}' (DEV-ONLY password -- change immediately).")
        else:
            print(f"Admin user '{admin_username}' already exists, skipping.")

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
