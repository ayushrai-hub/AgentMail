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
