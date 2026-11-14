from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine():
    return create_engine(
        get_settings().database_url.get_secret_value(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )


def get_db():
    # Services commit explicitly. Every failure/uncommitted read is rolled back on close.
    factory = sessionmaker(get_engine(), class_=Session, expire_on_commit=False)
    with factory() as session:
        yield session
