import secrets
import time
from functools import wraps
from typing import Callable, List, Tuple

from flask import (
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required, login_user
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    parse_authentication_credential_json,
    parse_registration_credential_json,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app import db
from app.auth.controllers import log_user_login
from app.auth.models import User
from app.forms import CredentialForm
from app.webauthn import webauthn_bp
from app.webauthn.models import WebauthnCredential

WEBAUTHN_CEREMONY_MAX_AGE_SECONDS = 5 * 60
WEBAUTHN_USER_HANDLE_BYTES = 32


class WebAuthnCeremonyError(ValueError):
    pass


def _get_relying_party_config() -> Tuple[str, str, str]:
    rp_id: str = current_app.config.get("WEBAUTHN_RP_ID", "")
    origin: str = current_app.config.get("WEBAUTHN_ORIGIN", "")
    rp_name: str = current_app.config.get("WEBAUTHN_RP_NAME", "")
    if not rp_id or not origin or not rp_name:
        current_app.logger.error("WebAuthn relying-party configuration is incomplete")
        raise RuntimeError("WebAuthn relying-party configuration is incomplete")
    return rp_id, origin, rp_name


def _store_challenge(ceremony: str, challenge: bytes) -> None:
    session[f"webauthn_{ceremony}_challenge"] = challenge.hex()
    session[f"webauthn_{ceremony}_started_at"] = time.time()


def _consume_challenge(ceremony: str) -> bytes:
    challenge_hex: object = session.pop(f"webauthn_{ceremony}_challenge", None)
    started_at: object = session.pop(f"webauthn_{ceremony}_started_at", None)
    if not isinstance(challenge_hex, str) or not isinstance(started_at, (int, float)):
        raise WebAuthnCeremonyError("No active WebAuthn ceremony")

    if time.time() - float(started_at) > WEBAUTHN_CEREMONY_MAX_AGE_SECONDS:
        raise WebAuthnCeremonyError("WebAuthn ceremony expired")

    try:
        return bytes.fromhex(challenge_hex)
    except ValueError as error:
        raise WebAuthnCeremonyError("Invalid WebAuthn ceremony") from error


def _user_handle_is_unique(user_handle: str) -> bool:
    existing_record = db.session.execute(
        db.select(WebauthnCredential).where(
            WebauthnCredential.user_handle == user_handle
        )
    ).first()
    return existing_record is None


def _generate_unique_user_handle() -> str:
    while True:
        user_handle = secrets.token_hex(WEBAUTHN_USER_HANDLE_BYTES)
        if _user_handle_is_unique(user_handle):
            return user_handle


@webauthn_bp.route("/")
@login_required
def webauthn_index() -> ResponseReturnValue:
    return redirect(url_for("auth.dashboard"))


@webauthn_bp.route("/login")
def webauthn_login() -> ResponseReturnValue:
    return redirect(
        url_for("wishlist.index" if current_user.is_authenticated else "auth.login")
    )


@webauthn_bp.route("/registration-options", methods=["POST"])
@login_required
def handler_generate_registration_options() -> ResponseReturnValue:
    rp_id, _, rp_name = _get_relying_party_config()
    exclude_credentials: List[PublicKeyCredentialDescriptor] = [
        PublicKeyCredentialDescriptor(
            id=credential.id,
            transports=credential.transport_types(),
        )
        for credential in current_user.webauthn_credentials
    ]
    user_handle = db.session.execute(
        db.select(WebauthnCredential.user_handle)
        .where(WebauthnCredential.rp_user_id == current_user.id)
        .limit(1)
    ).scalar_one_or_none()
    if user_handle is None:
        user_handle = _generate_unique_user_handle()

    options = generate_registration_options(
        rp_name=rp_name,
        rp_id=rp_id,
        user_id=bytes.fromhex(user_handle),
        user_name=current_user.email,
        user_display_name=current_user.username,
        exclude_credentials=exclude_credentials,
        authenticator_selection=AuthenticatorSelectionCriteria(
            user_verification=UserVerificationRequirement.REQUIRED,
            resident_key=ResidentKeyRequirement.REQUIRED,
            require_resident_key=True,
        ),
    )

    _store_challenge("registration", options.challenge)
    session["webauthn_registration_user_handle"] = user_handle
    session["webauthn_registration_user_id"] = current_user.id
    return options_to_json(options)


@webauthn_bp.post("/registration-verification")
@login_required
def handler_verify_registration_response() -> ResponseReturnValue:
    rp_id, origin, _ = _get_relying_party_config()
    body: object = request.get_json(silent=True)
    expected_user_id: object = session.pop("webauthn_registration_user_id", None)
    expected_user_handle: object = session.pop(
        "webauthn_registration_user_handle", None
    )

    try:
        expected_challenge = _consume_challenge("registration")
        if expected_user_id != current_user.id or not isinstance(
            expected_user_handle, str
        ):
            raise WebAuthnCeremonyError("Registration user did not match")
        if not isinstance(body, dict):
            raise WebAuthnCeremonyError("Invalid registration response")

        credential = parse_registration_credential_json(body)
        verification = verify_registration_response(
            credential=credential,
            expected_challenge=expected_challenge,
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=True,
        )
    except (WebAuthnException, WebAuthnCeremonyError, TypeError, ValueError):
        current_app.logger.warning(
            "WebAuthn registration verification failed", exc_info=True
        )
        return (
            jsonify(
                {
                    "verified": False,
                    "msg": "Registreringen kunne ikke bekreftes. Prøv igjen.",
                }
            ),
            400,
        )

    existing_credential = db.session.execute(
        db.select(WebauthnCredential).where(
            WebauthnCredential.id == verification.credential_id
        )
    ).scalar_one_or_none()
    if existing_credential is not None:
        return (
            jsonify(
                {
                    "verified": False,
                    "msg": "Denne sikkerhetsnøkkelen er allerede registrert.",
                }
            ),
            409,
        )

    transports = credential.response.transports or []
    new_credential = WebauthnCredential(
        id=verification.credential_id,
        public_key=verification.credential_public_key,
        user_handle=expected_user_handle,
        rp_user_id=current_user.id,
        sign_count=verification.sign_count,
        transports=",".join(transport.value for transport in transports) or None,
    )

    try:
        db.session.add(new_credential)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        current_app.logger.warning(
            "WebAuthn credential was already registered", exc_info=True
        )
        return (
            jsonify(
                {
                    "verified": False,
                    "msg": "Denne sikkerhetsnøkkelen er allerede registrert.",
                }
            ),
            409,
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to persist WebAuthn credential")
        abort(500)

    current_app.logger.info("Added WebAuthn credential for user %s", current_user.id)
    form = CredentialForm()
    return render_template(
        "name_security_key.html", entry_id=new_credential.entry_id, form=form
    )


@webauthn_bp.post("/authentication-options")
def handler_generate_authentication_options() -> ResponseReturnValue:
    rp_id, _, _ = _get_relying_party_config()
    body: object = request.get_json(silent=True)
    email = body.get("email") if isinstance(body, dict) else None
    user: User | None = None
    if isinstance(email, str) and email:
        user = db.session.execute(
            db.select(User).where(User.email == email.strip().casefold())
        ).scalar_one_or_none()

    allow_credentials = (
        [
            PublicKeyCredentialDescriptor(
                id=credential.id,
                transports=credential.transport_types(),
            )
            for credential in user.webauthn_credentials
        ]
        if user is not None
        else []
    )
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=allow_credentials,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    _store_challenge("authentication", options.challenge)
    if user is None:
        session.pop("webauthn_authentication_user_id", None)
    else:
        session["webauthn_authentication_user_id"] = user.id
    return options_to_json(options)


@webauthn_bp.post("/authentication-verification")
def handler_verify_authentication_response() -> ResponseReturnValue:
    rp_id, origin, _ = _get_relying_party_config()
    body: object = request.get_json(silent=True)
    expected_user_id: object = session.pop("webauthn_authentication_user_id", None)
    try:
        expected_challenge = _consume_challenge("authentication")
        if not isinstance(body, dict):
            raise WebAuthnCeremonyError("Invalid authentication response")
        credential = parse_authentication_credential_json(body)
        user_credential = db.session.execute(
            db.select(WebauthnCredential).where(
                WebauthnCredential.id == credential.raw_id
            )
        ).scalar_one_or_none()
        if user_credential is None:
            raise WebAuthnCeremonyError("Unknown WebAuthn credential")
        if expected_user_id is not None and (
            not isinstance(expected_user_id, int)
            or expected_user_id != user_credential.rp_user_id
        ):
            raise WebAuthnCeremonyError("WebAuthn credential did not match user")

        returned_user_handle = credential.response.user_handle
        expected_user_handle = bytes.fromhex(user_credential.user_handle)
        if returned_user_handle is None:
            if expected_user_id is None:
                raise WebAuthnCeremonyError("Missing WebAuthn user handle")
        elif returned_user_handle != expected_user_handle:
            raise WebAuthnCeremonyError("WebAuthn user handle did not match")

        verification = verify_authentication_response(
            credential=credential,
            expected_challenge=expected_challenge,
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=user_credential.public_key,
            credential_current_sign_count=user_credential.sign_count,
            require_user_verification=True,
        )
    except (WebAuthnException, WebAuthnCeremonyError, TypeError, ValueError):
        current_app.logger.warning(
            "WebAuthn authentication verification failed", exc_info=True
        )
        return (
            jsonify(
                {
                    "verified": False,
                    "msg": "Innloggingen kunne ikke bekreftes. Prøv igjen.",
                }
            ),
            400,
        )

    user_credential.sign_count = verification.new_sign_count
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to update WebAuthn sign count")
        abort(500)

    session.pop("webauthn_registration_user_handle", None)
    session.pop("webauthn_registration_user_id", None)
    login_user(user_credential.user)
    log_user_login(user_credential.rp_user_id, "security_key", user_credential.entry_id)
    return jsonify({"verified": True, "redirect": url_for("wishlist.index")})


def verify_credential_and_owner(
    view_function: Callable[..., ResponseReturnValue],
) -> Callable[..., ResponseReturnValue]:
    @wraps(view_function)
    def decorated_function(*args: object, **kwargs: object) -> ResponseReturnValue:
        form = CredentialForm()
        if not form.validate_on_submit():
            for field, errors in form.errors.items():
                for error in errors:
                    current_app.logger.warning(
                        "Credential form validation error in %s: %s", field, error
                    )
            abort(400)

        entry_id = form.entry_id.data
        credential = db.session.get(WebauthnCredential, entry_id)
        if credential is None or not credential.current_user_is_owner():
            current_app.logger.warning(
                "Unauthorized WebAuthn credential access attempt for entry %s",
                entry_id,
            )
            abort(403)
        return view_function(credential, *args, **kwargs)

    return decorated_function


@webauthn_bp.post("/update")
@login_required
@verify_credential_and_owner
def handler_update_credential(
    credential: WebauthnCredential,
) -> ResponseReturnValue:
    credential.label = request.values.get("label") or "Sikkerhetsnøkkel"
    db.session.add(credential)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to update WebAuthn credential")
        abort(500)

    if request.values.get("redirect") == "true":
        return redirect(url_for("auth.dashboard"))
    return "success", 200


@webauthn_bp.delete("/delete")
@login_required
@verify_credential_and_owner
def handler_delete_credential(
    credential: WebauthnCredential,
) -> ResponseReturnValue:
    db.session.delete(credential)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to delete WebAuthn credential")
        abort(500)
    return "success", 200
