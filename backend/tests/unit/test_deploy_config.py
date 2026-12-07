import json
from pathlib import Path

from app.config import normalize_database_url, parse_cors_origins


def test_normalize_database_url_converts_postgres_schemes_to_psycopg():
    assert (
        normalize_database_url("postgres://user:pass@db.example.com:5432/app")
        == "postgresql+psycopg://user:pass@db.example.com:5432/app"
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
