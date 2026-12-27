from datetime import datetime
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient

from app import create_app, db as _db
from app.auth.models import User, UserPreferences
from app.config import TestingConfig

# run test: uv run pytest -v


class TestAppFactory:
    """Verify the app factory produces a valid Flask application."""

    def test_app_is_created(self, app: Flask) -> None:
        assert app is not None

    def test_app_is_testing(self, app: Flask) -> None:
        assert app.config["TESTING"] is True

    def test_uses_sqlite_in_tests(self, app: Flask) -> None:
        assert "sqlite" in app.config["SQLALCHEMY_DATABASE_URI"]

    def test_only_images_are_kept_by_the_browser(self, client: FlaskClient) -> None:
        logo = client.get("/static/img/logo.png")
        assert logo.headers["Cache-Control"] == "max-age=86400"
        stylesheet = client.get("/static/css/main.css")
        assert stylesheet.headers["Cache-Control"] == "no-cache"
        missing = client.get("/static/img/missing.png")
        assert missing.status_code == 404
        assert missing.headers["Cache-Control"] == "max-age=0"

    def test_startup_adds_missing_preferences_only(self, tmp_path: Path) -> None:
        class FileConfig(TestingConfig):
            SQLALCHEMY_DATABASE_URI: str = f"sqlite:///{tmp_path / 'test.db'}"

        with create_app(config_class=FileConfig).app_context():
            for name in ("missing", "existing"):
                user: User = User.create(
                    first_name=name,
                    last_name="User",
                    email=f"{name}@example.com",
                    hashed_password="hash",
                    date_of_birth=datetime(1990, 1, 15),
                    username=name,
                )
                if name == "existing":
                    user.preferences = UserPreferences(show_claims=False)
                _db.session.add(user)
            _db.session.commit()

        with create_app(config_class=FileConfig).app_context():
            users = _db.session.execute(_db.select(User)).scalars()
            assert {user.username: user.preferences.show_claims for user in users} == {
                "missing": True,
                "existing": False,
            }


class TestAuthRoutes:
    """Smoke tests for authentication endpoints."""

    def test_login_page_returns_200(self, client: FlaskClient) -> None:
        response = client.get("/login")
        assert response.status_code == 200

    def test_unauthenticated_dashboard_redirects(self, client: FlaskClient) -> None:
        response = client.get("/dashboard")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


class TestUserModel:
    """Basic checks for the User model."""

    def test_create_user(self, sample_user: User) -> None:
        assert sample_user.id is not None
        assert sample_user.username == "testuser"
        assert sample_user.email == "test@example.com"
        assert sample_user.first_name == "Test"

    def test_user_repr(self, sample_user: User) -> None:
        assert "testuser" in repr(sample_user)
