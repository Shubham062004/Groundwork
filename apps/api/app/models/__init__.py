"""ORM models package.

Import all ORM model modules here so Base.metadata registers every table for Alembic.
"""

from app.db.base import Base

__all__ = ["Base"]
