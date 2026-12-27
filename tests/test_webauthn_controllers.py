import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask
from flask.testing import FlaskClient
from webauthn.helpers.structs import AuthenticatorTransport

from app import db
from app.auth.models import User
from app.webauthn.models import WebauthnCredential


@pytest.fixture()
def webauthn_app(app: Flask, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setitem(app.config, "WEBAUTHN_RP_ID", "example.com")
    monkeypatch.setitem(app.config, "WEBAUTHN_ORIGIN", "https://example.com")
    monkeypatch.setitem(app.config, "WEBAUTHN_RP_NAME", "Example")
    return app


class TestRegistrationOptions:
    def test_generates_discoverable_credential_options(
        self,
        webauthn_app: Flask,
        logged_in_client: FlaskClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        options = SimpleNamespace(challenge=b"registration-challenge")
        generate_options = Mock(return_value=options)
        monkeypatch.setattr(
            "app.webauthn.controllers.generate_registration_options",
            generate_options,
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.options_to_json",
            lambda _options: {"challenge": "encoded"},
        )

        response = logged_in_client.post("/webauthn/registration-options")

        assert response.status_code == 200
        call = generate_options.call_args.kwargs
        assert call["rp_id"] == "example.com"
        assert call["authenticator_selection"].resident_key == "required"
        assert call["authenticator_selection"].require_resident_key is True
        user_handle = bytes.fromhex(call["user_id"].hex())
        assert len(user_handle) == 32
        with logged_in_client.session_transaction() as session:
            assert session["webauthn_registration_challenge"] == (
                b"registration-challenge".hex()
            )
            assert session["webauthn_registration_user_handle"] == call["user_id"].hex()

    def test_rejects_get_requests(
        self, webauthn_app: Flask, logged_in_client: FlaskClient
    ) -> None:
        response = logged_in_client.get("/webauthn/registration-options")

        assert response.status_code == 405


class TestRegistrationVerification:
    def test_consumes_registration_challenge_before_verification(
        self,
        webauthn_app: Flask,
        logged_in_client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        user_handle = bytes.fromhex("11" * 32)
        credential = SimpleNamespace(
            response=SimpleNamespace(
                transports=[
                    AuthenticatorTransport.USB,
                    AuthenticatorTransport.NFC,
                ]
            )
        )
        verification = SimpleNamespace(
            credential_id=b"credential-id",
            credential_public_key=b"public-key",
            sign_count=0,
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.parse_registration_credential_json",
            Mock(return_value=credential),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.verify_registration_response",
            Mock(return_value=verification),
        )
        with logged_in_client.session_transaction() as session:
            session["webauthn_registration_challenge"] = b"challenge".hex()
            session["webauthn_registration_started_at"] = time.time()
            session["webauthn_registration_user_handle"] = user_handle.hex()
            session["webauthn_registration_user_id"] = sample_user.id

        first_response = logged_in_client.post(
            "/webauthn/registration-verification",
            json={"id": "credential"},
        )
        second_response = logged_in_client.post(
            "/webauthn/registration-verification",
            json={"id": "credential"},
        )

        assert first_response.status_code == 200
        assert second_response.status_code == 400
        stored_credential = db.session.execute(
            db.select(WebauthnCredential)
        ).scalar_one()
        assert stored_credential.transports == "usb,nfc"
        assert stored_credential.transport_types() == [
            AuthenticatorTransport.USB,
            AuthenticatorTransport.NFC,
        ]


class TestAuthentication:
    def test_options_do_not_depend_on_an_email_address(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        options = SimpleNamespace(challenge=b"authentication-challenge")
        generate_options = Mock(return_value=options)
        monkeypatch.setattr(
            "app.webauthn.controllers.generate_authentication_options",
            generate_options,
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.options_to_json",
            lambda _options: {"challenge": "encoded"},
        )

        response = client.post(
            "/webauthn/authentication-options",
            json={"email": "does-not-exist@example.com"},
        )

        assert response.status_code == 200
        call = generate_options.call_args.kwargs
        assert call["allow_credentials"] == []
        assert call["user_verification"] == "required"

    def test_options_include_existing_credentials_for_known_email(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        stored_credential = WebauthnCredential(
            id=b"credential-id",
            public_key=b"public-key",
            user_handle=(b"\x12" * 32).hex(),
            rp_user_id=sample_user.id,
            sign_count=0,
            transports="usb",
        )
        db.session.add(stored_credential)
        db.session.commit()
        options = SimpleNamespace(challenge=b"authentication-challenge")
        generate_options = Mock(return_value=options)
        monkeypatch.setattr(
            "app.webauthn.controllers.generate_authentication_options",
            generate_options,
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.options_to_json",
            lambda _options: {"challenge": "encoded"},
        )

        response = client.post(
            "/webauthn/authentication-options",
            json={"email": "TEST@EXAMPLE.COM"},
        )

        assert response.status_code == 200
        descriptors = generate_options.call_args.kwargs["allow_credentials"]
        assert len(descriptors) == 1
        assert descriptors[0].id == b"credential-id"
        assert descriptors[0].transports == [AuthenticatorTransport.USB]
        with client.session_transaction() as session:
            assert session["webauthn_authentication_user_id"] == sample_user.id

    def test_verification_is_one_time_and_updates_sign_count(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        user_handle = b"\x12" * 32
        stored_credential = WebauthnCredential(
            id=b"credential-id",
            public_key=b"public-key",
            user_handle=user_handle.hex(),
            rp_user_id=sample_user.id,
            sign_count=1,
            transports="usb",
        )
        db.session.add(stored_credential)
        db.session.commit()
        credential = SimpleNamespace(
            raw_id=stored_credential.id,
            response=SimpleNamespace(user_handle=user_handle),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.parse_authentication_credential_json",
            Mock(return_value=credential),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.verify_authentication_response",
            Mock(return_value=SimpleNamespace(new_sign_count=2)),
        )
        with client.session_transaction() as session:
            session["webauthn_authentication_challenge"] = b"challenge".hex()
            session["webauthn_authentication_started_at"] = time.time()

        first_response = client.post(
            "/webauthn/authentication-verification",
            json={"id": "credential"},
        )
        second_response = client.post(
            "/webauthn/authentication-verification",
            json={"id": "credential"},
        )

        assert first_response.status_code == 200
        assert first_response.json["verified"] is True
        assert second_response.status_code == 400
        db.session.refresh(stored_credential)
        assert stored_credential.sign_count == 2
        with client.session_transaction() as session:
            assert session["_user_id"] == str(sample_user.id)

    def test_verification_supports_legacy_credential_without_user_handle(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        stored_credential = WebauthnCredential(
            id=b"legacy-credential-id",
            public_key=b"public-key",
            user_handle=(b"\x12" * 30).hex(),
            rp_user_id=sample_user.id,
            sign_count=1,
            transports="usb",
        )
        db.session.add(stored_credential)
        db.session.commit()
        credential = SimpleNamespace(
            raw_id=stored_credential.id,
            response=SimpleNamespace(user_handle=None),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.parse_authentication_credential_json",
            Mock(return_value=credential),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.verify_authentication_response",
            Mock(return_value=SimpleNamespace(new_sign_count=2)),
        )
        with client.session_transaction() as session:
            session["webauthn_authentication_challenge"] = b"challenge".hex()
            session["webauthn_authentication_started_at"] = time.time()
            session["webauthn_authentication_user_id"] = sample_user.id

        response = client.post(
            "/webauthn/authentication-verification",
            json={"id": "legacy-credential"},
        )

        assert response.status_code == 200
        assert response.json["verified"] is True

    def test_discoverable_verification_uses_credential_owner(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        stored_credential = WebauthnCredential(
            id=b"discoverable-credential-id",
            public_key=b"public-key",
            user_handle=(b"\x12" * 30).hex(),
            rp_user_id=sample_user.id,
            sign_count=1,
            transports="internal",
        )
        db.session.add(stored_credential)
        db.session.commit()
        credential = SimpleNamespace(
            raw_id=stored_credential.id,
            response=SimpleNamespace(user_handle=None),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.parse_authentication_credential_json",
            Mock(return_value=credential),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.verify_authentication_response",
            Mock(return_value=SimpleNamespace(new_sign_count=2)),
        )
        with client.session_transaction() as session:
            session["webauthn_authentication_challenge"] = b"challenge".hex()
            session["webauthn_authentication_started_at"] = time.time()

        response = client.post(
            "/webauthn/authentication-verification",
            json={"id": "discoverable-credential"},
        )

        assert response.status_code == 200
        assert response.json["verified"] is True
        with client.session_transaction() as session:
            assert session["_user_id"] == str(sample_user.id)

    def test_email_bound_verification_does_not_require_matching_user_handle(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        stored_credential = WebauthnCredential(
            id=b"legacy-credential-id",
            public_key=b"public-key",
            user_handle=(b"\x12" * 30).hex(),
            rp_user_id=sample_user.id,
            sign_count=1,
            transports="usb",
        )
        db.session.add(stored_credential)
        db.session.commit()
        credential = SimpleNamespace(
            raw_id=stored_credential.id,
            response=SimpleNamespace(user_handle=b"legacy-browser-value"),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.parse_authentication_credential_json",
            Mock(return_value=credential),
        )
        monkeypatch.setattr(
            "app.webauthn.controllers.verify_authentication_response",
            Mock(return_value=SimpleNamespace(new_sign_count=2)),
        )
        with client.session_transaction() as session:
            session["webauthn_authentication_challenge"] = b"challenge".hex()
            session["webauthn_authentication_started_at"] = time.time()
            session["webauthn_authentication_user_id"] = sample_user.id

        response = client.post(
            "/webauthn/authentication-verification",
            json={"id": "legacy-credential"},
        )

        assert response.status_code == 200
        assert response.json["verified"] is True

    def test_posts_require_csrf_when_enabled(
        self,
        webauthn_app: Flask,
        client: FlaskClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setitem(webauthn_app.config, "WTF_CSRF_ENABLED", True)

        response = client.post(
            "/webauthn/authentication-options",
            json={},
        )

        assert response.status_code == 400
