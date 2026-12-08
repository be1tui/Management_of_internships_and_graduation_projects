from functools import lru_cache
from pathlib import Path

from alembic.script import ScriptDirectory


@lru_cache
def migration_heads() -> frozenset[str]:
    return frozenset(
        ScriptDirectory(str(Path(__file__).resolve().parents[2] / "alembic")).get_heads()
    )
