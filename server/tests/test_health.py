"""Health, router registration, and generated artifacts (contract + schema SQL) staying in sync with the code."""
from app.routers import ROUTER_NAMES
from scripts import export_openapi, gen_schema_sql


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_all_routers_registered(app):
    assert len(ROUTER_NAMES) == 19
    tags = {tag for item in app.openapi()["paths"].values() for op in item.values() for tag in op.get("tags", [])}
    assert set(ROUTER_NAMES) <= tags


def test_openapi_yaml_is_up_to_date():
    current = export_openapi.TARGET.read_text(encoding="utf-8")
    assert current == export_openapi.render(), "run: cd server && python -m scripts.export_openapi"


def test_schema_sql_is_up_to_date():
    current = gen_schema_sql.TARGET.read_text(encoding="utf-8")
    assert current == gen_schema_sql.render(), "run: cd server && python -m scripts.gen_schema_sql"


def test_prod_settings_refuse_dev_secrets():
    import pytest

    from app.config import Settings
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(_env_file=None, env="prod")
