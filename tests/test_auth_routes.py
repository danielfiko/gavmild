from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from typing import Dict, Generator
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient
from PIL import Image
from werkzeug.test import TestResponse

from app import bcrypt, db as _db
from app.auth.controllers import hash_password_to_string
from app.auth.models import ProfilePicture, User


def _create_login_user(
    email: str = "logintest@example.com",
    password: str = "testpassword",
    username: str = "logintestuser",
) -> User:
    """Create and persist a user with a real bcrypt hash."""
    user = User.create(
        first_name="Login",
        last_name="Tester",
        email=email,
        hashed_password=hash_password_to_string(password),
        date_of_birth=datetime(1990, 1, 1, tzinfo=timezone.utc),
        username=username,
    )
    _db.session.add(user)
    _db.session.commit()
    return user


class TestLoginPage:
    def test_get_returns_200(self, client: FlaskClient) -> None:
        response = client.get("/login")
        assert response.status_code == 200

    def test_authenticated_user_is_redirected(
        self, logged_in_client: FlaskClient
    ) -> None:
        response = logged_in_client.get("/login")
        assert response.status_code == 302
        assert "login" not in response.headers.get("Location", "")


class TestRegisterPage:
    def test_get_returns_200(self, client: FlaskClient) -> None:
        response = client.get("/superhemmelig-lag-konto-side")
        assert response.status_code == 200


class TestLoginApi:
    def test_valid_credentials_redirect_to_index(self, client: FlaskClient) -> None:
        _create_login_user()
        response = client.post(
            "/api/login",
            data={"email": "logintest@example.com", "password": "testpassword"},
        )
        assert response.status_code == 302
        assert "login" not in response.headers.get("Location", "")

    def test_invalid_credentials_redirect_back_to_login(
        self, client: FlaskClient
    ) -> None:
        _create_login_user()
        response = client.post(
            "/api/login",
            data={"email": "logintest@example.com", "password": "wrongpassword"},
        )
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")

    def test_unknown_email_redirects_to_login(self, client: FlaskClient) -> None:
        response = client.post(
            "/api/login",
            data={"email": "nobody@example.com", "password": "testpassword"},
        )
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")

    def test_invalid_form_redirects_to_login(self, client: FlaskClient) -> None:
        # Missing password (too short)
        response = client.post(
            "/api/login",
            data={"email": "not-an-email", "password": "short"},
        )
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")


class TestRegisterApi:
    def test_valid_registration_redirects_to_login(self, client: FlaskClient) -> None:
        response = client.post(
            "/api/register",
            data={
                "first_name": "New",
                "last_name": "Person",
                "email": "newperson@example.com",
                "password": "securepassword",
                "date_of_birth": "1990-01-15",
            },
        )
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")
        user: User = _db.session.execute(
            _db.select(User).where(User.email == "newperson@example.com")
        ).scalar_one()
        assert user.preferences.show_claims is True

    def test_duplicate_email_returns_error_text(
        self, client: FlaskClient, sample_user: User
    ) -> None:
        response = client.post(
            "/api/register",
            data={
                "first_name": "Dupe",
                "last_name": "User",
                "email": "test@example.com",  # already exists
                "password": "securepassword",
                "date_of_birth": "1990-01-15",
            },
        )
        assert response.status_code == 200
        assert "registrert" in response.get_data(as_text=True)

    def test_invalid_form_returns_error_text(self, client: FlaskClient) -> None:
        response = client.post("/api/register", data={})
        assert response.status_code == 200


class TestLogoutApi:
    def test_unauthenticated_redirects_to_login(self, client: FlaskClient) -> None:
        response = client.post("/api/logout")
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")

    def test_authenticated_user_is_logged_out(
        self, logged_in_client: FlaskClient
    ) -> None:
        response = logged_in_client.post("/api/logout")
        assert response.status_code == 302
        # Subsequent request should redirect to login
        follow = logged_in_client.get("/min-konto")
        assert follow.status_code == 302
        assert "login" in follow.headers.get("Location", "")


class TestChangePwApi:
    def test_valid_password_change_returns_success_text(
        self, client: FlaskClient
    ) -> None:
        _create_login_user(
            email="changepw@example.com",
            password="oldpassword",
            username="changepwuser",
        )
        response = client.post(
            "/api/change-pw",
            data={
                "email": "changepw@example.com",
                "password": "oldpassword",
                "new_password": "newpassword",
            },
        )
        assert response.status_code == 200
        assert "endret" in response.get_data(as_text=True)

    def test_wrong_old_password_returns_error_text(self, client: FlaskClient) -> None:
        _create_login_user(
            email="wrongpw@example.com",
            password="correctold",
            username="wrongpwuser",
        )
        response = client.post(
            "/api/change-pw",
            data={
                "email": "wrongpw@example.com",
                "password": "wrongold",
                "new_password": "newpassword",
            },
        )
        assert response.status_code == 200
        assert "feil" in response.get_data(as_text=True).lower()


@pytest.fixture()
def _no_birthdays() -> Generator[None, None, None]:
    """The sidebar's birthday query uses MySQL functions that SQLite lacks."""
    with patch.object(User, "upcoming_birthdays", return_value=[]):
        yield


def _profile_data(**overrides: str) -> Dict[str, str]:
    return {
        "first_name": "Kari",
        "last_name": "Nordmann",
        "email": "kari@example.com",
        "date_of_birth": "1992-05-17",
        **overrides,
    }


@pytest.mark.usefixtures("_no_birthdays")
class TestProfile:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/min-konto"),
            ("POST", "/min-konto/profil"),
            ("POST", "/min-konto/passord"),
            ("POST", "/min-konto/profilbilde"),
            ("POST", "/min-konto/profilbilde/fjern"),
            ("GET", "/profilbilde/1"),
        ],
    )
    def test_requires_login(self, client: FlaskClient, method: str, path: str) -> None:
        response = client.open(path, method=method)
        assert response.status_code == 302
        assert "login" in response.headers.get("Location", "")

    def test_page_shows_saved_values(self, logged_in_client: FlaskClient) -> None:
        html = logged_in_client.get("/min-konto").get_data(as_text=True)
        assert 'value="test@example.com"' in html
        assert 'value="1990-01-15"' in html
        assert "<h1>Min konto</h1>" in html
        assert '<span class="header-user">' in html
        assert 'href="/min-konto"><i class="fas fa-user"></i> Min konto</a>' in html
        assert 'href="/min-konto/add-security-key"' in html

    def test_back_link_survives_account_navigation(
        self, logged_in_client: FlaskClient
    ) -> None:
        response = logged_in_client.get(
            "/min-konto", headers={"Referer": "http://localhost/?filter=mine"}
        )
        assert 'href="/?filter=mine"' in response.get_data(as_text=True)

        response = logged_in_client.post(
            "/min-konto/profil",
            data={},
            headers={"Referer": "http://localhost/min-konto"},
        )
        assert 'href="/?filter=mine"' in response.get_data(as_text=True)

        response = logged_in_client.get(
            "/min-konto",
            headers={"Referer": "http://localhost/min-konto/add-security-key"},
        )
        assert 'href="/?filter=mine"' in response.get_data(as_text=True)
        response = logged_in_client.get(
            "/min-konto", headers={"Referer": "http://localhost/min-konto?refresh=1"}
        )
        assert 'href="/?filter=mine"' in response.get_data(as_text=True)

    @pytest.mark.parametrize(
        "referrer",
        [None, "http://localhost/min-konto", "https://example.com/elsewhere"],
    )
    def test_back_link_falls_back_to_home(
        self, logged_in_client: FlaskClient, referrer: str | None
    ) -> None:
        headers = {"Referer": referrer} if referrer else {}
        html = logged_in_client.get("/min-konto", headers=headers).get_data(
            as_text=True
        )
        assert (
            '<a href="/"><i class="fa-solid fa-arrow-left"></i><span>Tilbake</span></a>'
            in html
        )

    def test_security_key_back_link_points_to_account(
        self, logged_in_client: FlaskClient
    ) -> None:
        html = logged_in_client.get("/min-konto/add-security-key").get_data(
            as_text=True
        )
        assert 'href="/min-konto" class="link-accent"' in html

    @pytest.mark.parametrize(
        ("method", "old_path", "new_path"),
        [
            ("GET", "/dashboard?tab=profil", "/min-konto?tab=profil"),
            ("GET", "/dashboard/add-security-key", "/min-konto/add-security-key"),
            ("POST", "/dashboard/profil", "/min-konto/profil"),
        ],
    )
    def test_old_account_urls_redirect(
        self, client: FlaskClient, method: str, old_path: str, new_path: str
    ) -> None:
        response = client.open(old_path, method=method)
        assert response.status_code == 308
        assert response.headers["Location"] == new_path

    def test_update_saves_all_fields(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        response = logged_in_client.post(
            "/min-konto/profil", data=_profile_data(email=" Kari@Example.com ")
        )
        assert response.status_code == 302
        _db.session.refresh(sample_user)
        assert sample_user.first_name == "Kari"
        assert sample_user.last_name == "Nordmann"
        assert sample_user.email == "kari@example.com"
        assert sample_user.date_of_birth == datetime(1992, 5, 17)

    def test_own_email_can_be_kept(self, logged_in_client: FlaskClient) -> None:
        response = logged_in_client.post(
            "/min-konto/profil", data=_profile_data(email="test@example.com")
        )
        assert response.status_code == 302

    def test_email_of_other_user_is_rejected(
        self, logged_in_client: FlaskClient, sample_user: User, other_user: User
    ) -> None:
        response = logged_in_client.post(
            "/min-konto/profil", data=_profile_data(email=other_user.email.upper())
        )
        assert "allerede i bruk" in response.get_data(as_text=True)
        _db.session.refresh(sample_user)
        assert sample_user.email == "test@example.com"
        assert sample_user.first_name == "Test"

    @pytest.mark.parametrize(
        "overrides",
        [
            {"first_name": "   "},
            {"email": "ikke-en-adresse"},
            {"date_of_birth": ""},
            {"date_of_birth": "1899-12-31"},
            {"date_of_birth": (date.today() + timedelta(days=2)).isoformat()},
        ],
    )
    def test_invalid_values_are_rejected(
        self,
        logged_in_client: FlaskClient,
        sample_user: User,
        overrides: Dict[str, str],
    ) -> None:
        response = logged_in_client.post(
            "/min-konto/profil", data=_profile_data(**overrides)
        )
        assert response.status_code == 200
        assert "profile-field-errors" in response.get_data(as_text=True)
        _db.session.refresh(sample_user)
        assert sample_user.first_name == "Test"

    def test_cannot_make_self_admin(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        logged_in_client.post("/min-konto/profil", data=_profile_data(is_admin="y"))
        _db.session.refresh(sample_user)
        assert sample_user.first_name == "Kari"
        assert not sample_user.is_admin


@pytest.mark.usefixtures("_no_birthdays")
class TestProfilePassword:
    @pytest.fixture(autouse=True)
    def _set_password(self, sample_user: User) -> None:
        sample_user.password = hash_password_to_string(password="oldpassword")
        _db.session.commit()

    @staticmethod
    def _post(
        client: FlaskClient, current: str, new: str, confirm: str | None = None
    ) -> str:
        response = client.post(
            "/min-konto/passord",
            data={
                "current_password": current,
                "new_password": new,
                "confirm_password": new if confirm is None else confirm,
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        return response.get_data(as_text=True)

    def test_password_is_changed(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        html = self._post(logged_in_client, current="oldpassword", new="newpassword")
        assert "Passordet ble endret" in html
        _db.session.refresh(sample_user)
        assert bcrypt.check_password_hash(sample_user.password, "newpassword")

    @pytest.mark.parametrize(
        ("current", "new", "confirm", "message"),
        [
            ("wrongpassword", "newpassword", None, "passord er feil"),
            ("oldpassword", "newpassword", "different", "ikke like"),
            ("oldpassword", "short", None, "minst 8 tegn"),
            # 40 characters, but 80 bytes
            ("oldpassword", "å" * 40, None, "for langt"),
            ("å" * 40, "newpassword", None, "for langt"),
        ],
    )
    def test_invalid_change_is_rejected(
        self,
        logged_in_client: FlaskClient,
        sample_user: User,
        current: str,
        new: str,
        confirm: str | None,
        message: str,
    ) -> None:
        html = self._post(logged_in_client, current=current, new=new, confirm=confirm)
        assert message in html
        _db.session.refresh(sample_user)
        assert bcrypt.check_password_hash(sample_user.password, "oldpassword")


def _image_bytes(image_format: str = "PNG", orientation: int | None = None) -> bytes:
    """A 60x40 image with a red left half and a blue right half."""
    image: Image.Image = Image.new(mode="RGB", size=(60, 40), color="blue")
    image.paste("red", (0, 0, 30, 40))
    exif: Image.Exif = Image.Exif()
    if orientation is not None:
        exif[0x0112] = orientation
    output: BytesIO = BytesIO()
    image.save(output, format=image_format, exif=exif)
    return output.getvalue()


@pytest.mark.usefixtures("_no_birthdays")
class TestProfilePicture:
    @staticmethod
    def _upload(client: FlaskClient, data: bytes) -> TestResponse:
        return client.post(
            "/min-konto/profilbilde",
            data={"picture": (BytesIO(data), "bilde.png")},
            content_type="multipart/form-data",
        )

    def test_picture_replaces_initial(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        assert "/profilbilde/" not in logged_in_client.get("/").get_data(as_text=True)
        assert self._upload(logged_in_client, _image_bytes()).status_code == 302

        _db.session.refresh(sample_user)
        url: str | None = sample_user.profile_picture_url
        assert url is not None
        assert url in logged_in_client.get("/").get_data(as_text=True)
        response = logged_in_client.get(url)
        assert response.mimetype == "image/webp"
        assert response.cache_control.private
        with Image.open(BytesIO(response.data)) as image:
            assert image.size == (320, 320)

    def test_phone_rotation_is_applied_and_metadata_removed(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        self._upload(logged_in_client, _image_bytes("JPEG", orientation=6))
        response = logged_in_client.get(f"/profilbilde/{sample_user.id}")
        with Image.open(BytesIO(response.data)) as image:
            assert not image.getexif()
            top = image.convert("RGB").getpixel((160, 20))
            bottom = image.convert("RGB").getpixel((160, 300))
        assert top[0] > 200 and top[2] < 60
        assert bottom[2] > 200 and bottom[0] < 60

    def test_new_picture_gets_new_address(
        self, logged_in_client: FlaskClient, sample_user: User
    ) -> None:
        self._upload(logged_in_client, _image_bytes())
        _db.session.refresh(sample_user)
        first: str | None = sample_user.profile_picture_url
        self._upload(logged_in_client, _image_bytes("JPEG"))
        _db.session.expire_all()
        assert sample_user.profile_picture_url != first

    def test_remove(self, logged_in_client: FlaskClient, sample_user: User) -> None:
        self._upload(logged_in_client, _image_bytes())
        logged_in_client.post("/min-konto/profilbilde/fjern")
        # Removing twice is harmless
        response = logged_in_client.post("/min-konto/profilbilde/fjern")
        assert response.status_code == 302
        assert _db.session.get(ProfilePicture, sample_user.id) is None
        response = logged_in_client.get(f"/profilbilde/{sample_user.id}")
        assert response.status_code == 404

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            (b"ikke et bilde", "kunne ikke lese"),
            (_image_bytes()[:60], "kunne ikke lese"),
            (_image_bytes("GIF"), "kunne ikke lese"),
            (b"x" * (10 * 1024 * 1024 + 1), "over 10 MB"),
        ],
    )
    def test_unusable_files_are_rejected(
        self,
        logged_in_client: FlaskClient,
        sample_user: User,
        data: bytes,
        message: str,
    ) -> None:
        response = self._upload(logged_in_client, data)
        assert message in response.get_data(as_text=True)
        assert _db.session.get(ProfilePicture, sample_user.id) is None

    def test_too_many_pixels_is_rejected(self, logged_in_client: FlaskClient) -> None:
        with patch("app.auth.controllers.MAX_PROFILE_PICTURE_PIXELS", 100):
            response = self._upload(logged_in_client, _image_bytes())
        assert "for stort" in response.get_data(as_text=True)

    def test_missing_file_is_rejected(self, logged_in_client: FlaskClient) -> None:
        response = logged_in_client.post("/min-konto/profilbilde")
        assert "Velg et bilde" in response.get_data(as_text=True)
