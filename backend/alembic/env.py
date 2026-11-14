from logging.config import fileConfig

from sqlalchemy import create_engine, text

from alembic import context
from app.core.config import get_settings
from app.db.schema_verification import verify_schema

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

if context.is_offline_mode():
    raise RuntimeError("Offline migration bị tắt: cần kiểm schema thực trước baseline")


def run_migrations(connection):
    # One migration process at a time, transaction-scoped lock.
    connection.execute(text("SELECT pg_advisory_xact_lock(41770101)"))
    context.configure(connection=connection, target_metadata=None, transaction_per_migration=False)
    with context.begin_transaction():
        context.run_migrations()
    verify_schema(connection)


provided_connection = config.attributes.get("connection")
if provided_connection is not None:
    run_migrations(provided_connection)
else:
    engine = create_engine(get_settings().database_url.get_secret_value(), hide_parameters=True)
    with engine.begin() as connection:
        run_migrations(connection)
