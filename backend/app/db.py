from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

_kw = {"connect_args": {"check_same_thread": False}} if settings.database_url.startswith("sqlite") else {"pool_pre_ping": True}
engine = create_engine(settings.database_url, **_kw)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

_ROOT = Path(__file__).resolve().parent.parent


class Base(DeclarativeBase):
    pass


def init_db():
    """Bring the schema up to date with Alembic.

    A database created by an older version of this app (tables exist, but no alembic_version) is
    stamped as already being at the baseline instead of being re-created.
    """
    from alembic import command
    from alembic.config import Config

    from . import models  # noqa: F401

    cfg = Config(str(_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_ROOT / "migrations"))
    tables = set(inspect(engine).get_table_names())
    if "documents" in tables and "alembic_version" not in tables:
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")
