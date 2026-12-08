"""The test database guard must stop the tests from erasing the real database."""
import pytest

from .conftest import check_test_database

REAL = "postgresql+psycopg://paperwise@127.0.0.1:5433/paperwise"


def test_the_default_test_database_is_accepted():
    check_test_database("postgresql+psycopg://paperwise@127.0.0.1:5433/paperwise_test", REAL)


@pytest.mark.parametrize("url", [
    REAL,
    "postgresql+psycopg://paperwise@localhost:5433/paperwise",
    "postgresql+psycopg://paperwise@[::1]:5433/paperwise",
    "postgresql+psycopg://paperwise@127.0.0.1:5433/other",
    "postgresql+psycopg://paperwise@127.0.0.1:5433/",
])
def test_the_real_database_is_refused_however_it_is_spelled(url):
    with pytest.raises(RuntimeError):
        check_test_database(url, REAL)


def test_a_test_name_equal_to_the_real_name_is_refused():
    with pytest.raises(RuntimeError):
        check_test_database("postgresql+psycopg://x@localhost/app_test", "postgresql+psycopg://x@127.0.0.1/app_test")


def test_models_match_the_migrations(engine):
    """A model change without a migration would leave real databases without the column."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.db.models import Base

    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)
    assert differences == [], f"Models and migrations differ; add a migration: {differences}"
