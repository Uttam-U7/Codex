from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

engine = create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def initialize_database() -> None:
    from . import models  # noqa: F401

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(connection)
        connection.execute(text("ALTER TABLE resumes ADD COLUMN IF NOT EXISTS email_sent_at TIMESTAMPTZ"))
        connection.execute(text("ALTER TABLE resumes ADD COLUMN IF NOT EXISTS email_action VARCHAR(24)"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
