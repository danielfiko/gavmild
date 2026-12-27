"""Shared lists: guests with the secret link see one list and can claim wishes."""

import logging
import secrets
from dataclasses import dataclass
from typing import List
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app import db
from app.forms import GuestClaimForm
from app.wishlist.models import GuestClaim, Wish, WishList

GUEST_COOKIE = "gavmild_guest"
GUEST_COOKIE_MAX_AGE = 60 * 60 * 24 * 365

shared_bp = Blueprint("shared", __name__, url_prefix="/delt")


@dataclass
class SharedWish:
    """Everything a guest gets to see about a wish. Never add who has claimed it."""

    id: int
    title: str
    description: str | None
    img_url: str
    url: str | None
    domain: str | None
    price: str | None
    quantity: int
    desired: bool
    claimed: bool
    claimed_by_guest: bool
    deleted: bool


@shared_bp.after_request
def protect_secret_link(response: Response) -> Response:
    """Keep the link out of search engines, caches, and the logs of linked shops."""
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def _get_shared_list(token: str) -> WishList | None:
    return db.session.execute(
        db.select(WishList).where(
            WishList.share_token == token, WishList.archived_at.is_(None)
        )
    ).scalar_one_or_none()


def _inactive_link() -> tuple[str, int]:
    return render_template(
        "wishlist/shared_list_inactive.html", page_title="Lenken virker ikke"
    ), 404


def _to_shared_wish(wish: Wish, guest_key: str | None, is_owner: bool) -> SharedWish:
    # Only web links, since other schemes could run code in the guest's browser
    parts = urlsplit(wish.url or "")
    has_link = parts.scheme in ("http", "https") and bool(parts.netloc)
    return SharedWish(
        id=wish.id,
        title=wish.title,
        description=wish.description,
        img_url=wish.img_url or url_for("static", filename="img/gift-default.png"),
        url=wish.url if has_link else None,
        domain=parts.netloc.removeprefix("www.") if has_link else None,
        price=f"{wish.price:,}".replace(",", " ") if wish.price else None,
        quantity=wish.quantity,
        desired=wish.desired,
        # The owner must not find out what is claimed
        claimed=wish.is_claimed and not is_owner,
        claimed_by_guest=(
            guest_key is not None
            and wish.guest_claim is not None
            and wish.guest_claim.guest_key == guest_key
            and not is_owner
        ),
        deleted=wish.deleted_at is not None,
    )


@shared_bp.get("/<token>")
def shared_list(token: str) -> str | Response | tuple[str, int]:
    wish_list = _get_shared_list(token=token)
    if wish_list is None:
        return _inactive_link()

    is_owner = current_user.is_authenticated and current_user.id == wish_list.user_id
    if current_user.is_authenticated and not is_owner:
        # Users claim with their own account
        return redirect(url_for("wishlist.user", user_id=wish_list.user_id))

    guest_key = request.cookies.get(GUEST_COOKIE)
    visible = Wish.deleted_at.is_(None)
    if guest_key and not is_owner:
        # Guests must find out if a wish they have claimed is deleted
        visible = or_(visible, Wish.guest_claim.has(GuestClaim.guest_key == guest_key))
    wishes: List[Wish] = list(
        db.session.scalars(
            db.select(Wish)
            .options(selectinload(Wish.claims))
            .where(Wish.list_id == wish_list.id, visible)
            .order_by(Wish.desired.desc(), Wish.date_created.desc())
        )
    )
    guest_name = (
        db.session.scalar(
            db.select(GuestClaim.guest_name)
            .where(GuestClaim.guest_key == guest_key)
            .order_by(GuestClaim.date.desc())
            .limit(1)
        )
        if guest_key
        else None
    )
    return render_template(
        "wishlist/shared_list.html",
        page_title=f"{wish_list.user.first_name}s ønskeliste",
        wish_list=wish_list,
        owner_name=wish_list.user.first_name,
        is_owner=is_owner,
        wishes=[
            _to_shared_wish(wish=wish, guest_key=guest_key, is_owner=is_owner)
            for wish in wishes
        ],
        form=GuestClaimForm(formdata=None),
        guest_name=guest_name or "",
        token=token,
    )


def _change_failed(message: str, token: str) -> Response:
    db.session.rollback()
    flash(message, "error")
    return redirect(url_for("shared.shared_list", token=token))


@shared_bp.post("/<token>/wish/<int:wish_id>/claim")
def claim(token: str, wish_id: int) -> Response | tuple[str, int]:
    if current_user.is_authenticated:
        return redirect(url_for("shared.shared_list", token=token))

    form = GuestClaimForm()
    # Lock first, so that the checks below see the newest data
    wish = Wish.get_locked_for_claim(wish_id=wish_id)
    wish_list = _get_shared_list(token=token)
    if wish_list is None:
        db.session.rollback()
        return _inactive_link()
    if wish is None or wish.deleted_at is not None or wish.list_id != wish_list.id:
        return _change_failed(message="Ønsket er ikke på listen lenger.", token=token)
    if not form.validate():
        errors = form.guest_name.errors or ["Noe gikk galt. Prøv igjen."]
        return _change_failed(message=errors[0], token=token)
    if wish.is_claimed:
        return _change_failed(
            message=f"«{wish.title}» er allerede tatt. Velg gjerne et annet ønske.",
            token=token,
        )

    guest_key = request.cookies.get(GUEST_COOKIE) or ""
    if len(guest_key) != 43:
        guest_key = secrets.token_urlsafe(32)
    wish.guest_claim = GuestClaim(guest_name=form.guest_name.data, guest_key=guest_key)
    try:
        db.session.commit()
    except SQLAlchemyError:
        logging.exception("Error when a guest claimed wish %d.", wish_id)
        return _change_failed(
            message="Det oppstod en feil. Prøv igjen.",
            token=token,
        )

    response = make_response(
        redirect(url_for("shared.shared_list", token=token, _anchor=f"onske-{wish_id}"))
    )
    response.set_cookie(
        key=GUEST_COOKIE,
        value=guest_key,
        max_age=GUEST_COOKIE_MAX_AGE,
        path=shared_bp.url_prefix,
        secure=bool(current_app.config["SESSION_COOKIE_SECURE"]),
        httponly=True,
        samesite="Lax",
    )
    return response


@shared_bp.post("/<token>/wish/<int:wish_id>/unclaim")
def unclaim(token: str, wish_id: int) -> Response | tuple[str, int]:
    wish_list = _get_shared_list(token=token)
    if wish_list is None:
        return _inactive_link()

    wish = db.session.get(Wish, wish_id)
    guest_key = request.cookies.get(GUEST_COOKIE)
    if (
        wish is None
        or wish.list_id != wish_list.id
        or wish.guest_claim is None
        or guest_key is None
        or wish.guest_claim.guest_key != guest_key
    ):
        return _change_failed(
            message="Bare nettleseren som tok ønsket, kan angre.", token=token
        )

    wish.guest_claim = None
    try:
        db.session.commit()
    except SQLAlchemyError:
        logging.exception("Error when a guest unclaimed wish %d.", wish_id)
        return _change_failed(message="Det oppstod en feil. Prøv igjen.", token=token)
    return redirect(
        url_for("shared.shared_list", token=token, _anchor=f"onske-{wish_id}")
    )
