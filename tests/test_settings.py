from pydantic import ValidationError
import pytest

from app.core.settings import ROOT_DIR, Settings


def test_settings_load_explicit_dotenv_and_parse_origins(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite://\n"
        "JWT_SECRET=temporary-test-secret-with-more-than-32-characters\n"
        "CORS_ALLOWED_ORIGINS=https://one.example, https://two.example\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.delenv("JWT_SECRET")
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS")

    settings = Settings(_env_file=env_file)

    assert settings.database_url == "sqlite://"
    assert settings.cors_origins == ["https://one.example", "https://two.example"]
    assert Settings.model_config["env_file"] == ROOT_DIR / ".env"


def test_process_environment_overrides_env_file_and_optional_providers_default_empty(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite:///from-file.db\n"
        "JWT_SECRET=file-secret-with-at-least-32-characters\n"
        "CORS_ALLOWED_ORIGINS=https://from-file.example\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("JWT_SECRET", "environment-secret-with-at-least-32-characters")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://from-environment.example")

    settings = Settings(_env_file=env_file)

    assert settings.database_url == "sqlite://"
    assert settings.jwt_secret.get_secret_value() == "environment-secret-with-at-least-32-characters"
    assert settings.cors_origins == ["https://from-environment.example"]
    assert settings.spacetrack_username == ""
    assert settings.n2yo_api_key.get_secret_value() == ""


def test_settings_reject_blank_database_and_short_secret():
    with pytest.raises(ValidationError):
        Settings(database_url="", jwt_secret="a" * 32)
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite://", jwt_secret="short")


def test_settings_reject_unsupported_database_scheme():
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://user:pass@localhost/db", jwt_secret="a" * 32)
