from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.db.models import Base

url = context.config.attributes.get("database_url") or get_settings().database_url
engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
