import json
from pathlib import Path

from sqlalchemy.pool import NullPool

from app.config import normalize_database_url, parse_cors_origins, uses_transaction_pooler
from app.db.session import _engine_kwargs


def test_normalize_database_url_converts_postgres_schemes_to_psycopg():
    assert (
        normalize_database_url("postgres://user:pass@db.example.com:5432/app")
        == "postgresql+psycopg://user:pass@db.example.com:5432/app?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://user:pass@db.example.com:5432/app?sslmode=require")
        == "postgresql+psycopg://user:pass@db.example.com:5432/app?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql+psycopg://localhost:5432/agentmail_lab")
        == "postgresql+psycopg://localhost:5432/agentmail_lab"
    )
    assert normalize_database_url("sqlite:///./test.db") == "sqlite:///./test.db"


def test_normalize_database_url_strips_spurious_at_signs_before_hostname():
    from sqlalchemy.engine.url import make_url

    # Extra @ before host is a common paste error; SQLAlchemy keeps "@aws-0-…"
    repaired = normalize_database_url(
        "postgresql://postgres.abc:secret@@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres"
    )
    assert (
        repaired
        == "postgresql+psycopg://postgres.abc:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert make_url(repaired).host == "aws-0-ap-northeast-1.pooler.supabase.com"
    assert uses_transaction_pooler(repaired) is True

    # Triple @ matches the live Vercel failure host '@@aws-0-…'
    repaired_double = normalize_database_url(
        "postgresql://postgres.abc:secret@@@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres"
    )
    assert make_url(repaired_double).host == "aws-0-ap-northeast-1.pooler.supabase.com"
    assert "@@" not in make_url(repaired_double).host

    # Netloc that is only @@host
    repaired_bare = normalize_database_url(
        "postgresql://@@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres"
    )
    assert make_url(repaired_bare).host == "aws-0-ap-northeast-1.pooler.supabase.com"


def test_supabase_transaction_pooler_uses_null_pool_and_disables_prepared_statements():
    url = normalize_database_url(
        "postgresql://postgres.abc:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres"
    )
    assert "sslmode=require" in url
    assert uses_transaction_pooler(url) is True
    kwargs = _engine_kwargs(url)
    assert kwargs["poolclass"] is NullPool
    assert kwargs["connect_args"]["prepare_threshold"] is None
    assert kwargs["pool_pre_ping"] is True


def test_local_postgres_keeps_default_pool():
    kwargs = _engine_kwargs("postgresql+psycopg://localhost:5432/agentmail_lab")
    assert "poolclass" not in kwargs
    assert kwargs["pool_pre_ping"] is True


def test_serverless_runtime_skips_create_all_helper():
    from app.main import _is_serverless_runtime
    import os

    previous = os.environ.get("VERCEL")
    try:
        os.environ["VERCEL"] = "1"
        assert _is_serverless_runtime() is True
        os.environ.pop("VERCEL", None)
        os.environ.pop("AWS_LAMBDA_FUNCTION_NAME", None)
        assert _is_serverless_runtime() is False
    finally:
        if previous is None:
            os.environ.pop("VERCEL", None)
        else:
            os.environ["VERCEL"] = previous



def test_parse_cors_origins_splits_trims_and_preserves_localhost():
    assert parse_cors_origins("https://app.vercel.app/, https://lab.example.com ") == [
        "https://app.vercel.app",
        "https://lab.example.com",
        "http://localhost:3000",
    ]
    assert parse_cors_origins("http://localhost:3000") == ["http://localhost:3000"]


def test_vercel_services_keep_backend_private_and_route_public_api_to_frontend():
    config = json.loads((Path(__file__).resolve().parents[3] / "vercel.json").read_text())
    assert config["services"]["frontend"]["root"] == "frontend/"
    assert config["services"]["frontend"]["framework"] == "nextjs"
    assert config["services"]["frontend"]["bindings"] == [
        {
            "type": "service",
            "service": "backend",
            "format": "url",
            "env": "BACKEND_INTERNAL_URL",
        }
    ]
    assert config["services"]["backend"]["root"] == "backend/"
    assert config["services"]["backend"]["framework"] == "fastapi"
    assert config["services"]["backend"]["entrypoint"] == "app.main:app"
    assert "worker" not in config["services"]
    assert "daemons" not in config
    rewrites = config["rewrites"]
    assert rewrites[0] == {"source": "/api", "destination": {"service": "frontend"}}
    assert rewrites[1] == {"source": "/api/(.*)", "destination": {"service": "frontend"}}
    assert rewrites[2] == {"source": "/(.*)", "destination": {"service": "frontend"}}
    assert all(rule["destination"]["service"] == "frontend" for rule in rewrites)
    assert all("destination" not in rule or isinstance(rule["destination"], dict) for rule in rewrites)
