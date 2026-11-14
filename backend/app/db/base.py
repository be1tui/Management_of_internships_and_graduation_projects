from threading import Lock

from sqlalchemy import MetaData
from sqlalchemy.ext.automap import automap_base

_bases = {}
_lock = Lock()


def get_models(engine):
    """Map all physical columns/types/FKs without reconstructing or weakening the DDL.

    Reflection is lazy (never during import or /health/live). Migrations remain the
    sole schema authority. DTOs explicitly whitelist fields and never serialize ORM rows.
    """
    with _lock:
        if engine not in _bases:
            metadata = MetaData(schema="public")
            metadata.reflect(bind=engine, views=False)
            metadata.remove(
                metadata.tables["public.alembic_version"]
            ) if "public.alembic_version" in metadata.tables else None
            base = automap_base(metadata=metadata)
            base.prepare(generate_relationship=lambda *args, **kwargs: None)
            _bases[engine] = base
        return _bases[engine]
