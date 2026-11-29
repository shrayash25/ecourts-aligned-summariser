from sqlalchemy import create_engine

from alembic import context
from ecourts_rag.config import get_settings
from ecourts_rag.store.models import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or get_settings().database_url

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
