import logging
import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.types import Text, TypeDecorator

from app.config import settings

logger = logging.getLogger("flow.database")

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class JSONText(TypeDecorator):
    """Keep JSON-shaped Python values compatible with legacy TEXT columns."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value


def run_migrations(database_url: str | None = None, revision: str = "head") -> None:
    """Upgrade the configured database to the latest Alembic revision."""
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "alembic"))
    if database_url:
        alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, revision)


def initialize_schema() -> None:
    """Apply the explicit schema policy for the current environment."""
    mode = settings.DATABASE_SCHEMA_MODE
    if mode == "migrate":
        run_migrations()
    elif mode == "create_all":
        logger.warning("Using create_all for disposable or development database")
        Base.metadata.create_all(bind=engine)
    elif mode == "none":
        logger.info("Skipping schema initialization; external migration is required")
    else:  # pragma: no cover - Literal validation prevents this
        raise ValueError(f"Unsupported DATABASE_SCHEMA_MODE: {mode}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()