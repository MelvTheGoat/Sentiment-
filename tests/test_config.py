from earnings_sentiment.config import Settings


def test_cors_origins_accepts_comma_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.com, https://b.com")
    assert Settings(_env_file=None).cors_origins == ["https://a.com", "https://b.com"]


def test_cors_origins_accepts_json_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.com"]')
    assert Settings(_env_file=None).cors_origins == ["https://a.com"]


def test_postgres_url_gets_driver_name(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pw@host:5432/db")
    assert Settings(_env_file=None).database_url == "postgresql+psycopg://user:pw@host:5432/db"


def test_sqlite_url_is_unchanged(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    assert Settings(_env_file=None).database_url == "sqlite:///x.db"


def test_llm_scorer_is_off_by_default(monkeypatch):
    monkeypatch.delenv("LLM_SCORER_ENABLED", raising=False)
    assert Settings(_env_file=None).llm_scorer_enabled is False
