import pytest

from app.core.config import Settings


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://"])
def test_postgres_urls_get_the_psycopg_driver(prefix):
    s = Settings(_env_file=None, database_url=f"{prefix}u:p@h/db")
    assert s.database_url == "postgresql+psycopg://u:p@h/db"


def test_other_urls_untouched():
    assert Settings(_env_file=None, database_url="sqlite:///x.db").database_url == "sqlite:///x.db"
    url = "postgresql+psycopg://u@h/db"
    assert Settings(_env_file=None, database_url=url).database_url == url
