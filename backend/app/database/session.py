from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import model_registry  # noqa: F401


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=settings.db_echo,
        hide_parameters=True,
        connect_args={"connect_timeout": 5, "init_command": "SET time_zone = '+00:00'"},
    )


def get_db() -> Iterator[Session]:
    with Session(get_engine(), autoflush=False, expire_on_commit=False) as session:
        yield session