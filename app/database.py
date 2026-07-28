"""
Database engine/session setup.

Uses SQLite for zero-config local demo, but is written against the SQLAlchemy
ORM so swapping in Postgres for a "real enterprise" deployment is a one-line
change (just swap DATABASE_URL).
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./helpdesk.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def reset_db():
    """Drop + recreate all tables. Used between eval episodes so every
    scenario starts from a clean, deterministic environment state —
    exactly how you'd reset an RL environment between rollouts."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
