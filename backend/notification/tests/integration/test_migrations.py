import pytest
from alembic import command
from alembic_support import alembic_config

pytestmark = pytest.mark.integration


def test_the_migrations_leave_the_schema_the_code_expects(database_url: str):
    # raises when autogenerate would still find a difference between the tables in the code and the database
    command.check(alembic_config(database_url))
