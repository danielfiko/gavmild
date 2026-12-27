from datetime import datetime, timezone

import pytest
from flask import Flask, g
from flask.testing import FlaskClient

from app import db
from app.auth.models import User, UserPreferences
from app.wishlist.models import ClaimedWish, GuestClaim, Wish, WishList

TOKEN = "t" * 43
CLAIM_URL = "/delt/{token}/wish/{wish_id}/{action}"


@pytest.fixture(autouse=True)
def _separate_logins(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests share one app context, where Flask-Login remembers the last user."""
    original_open = FlaskClient.open

    def open_without_cached_user(self: FlaskClient, *args, **kwargs):
        g.pop("_login_user", None)
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(FlaskClient, "open", open_without_cached_user)


@pytest.fixture()
def shared_wish(sample_wish: Wish, sample_wish_list: WishList) -> Wish:
    sample_wish_list.share_token = TOKEN
    sample_wish.url = ""
    db.session.commit()
    return sample_wish


@pytest.fixture()
def other_client(app: Flask, other_user: User) -> FlaskClient:
    """A test client logged in as other_user, who can see claims."""
    db.session.add(UserPreferences.create(user_id=other_user.id))
    db.session.commit()
    test_client = app.test_client()
    with test_client.session_transaction() as sess:
        sess["_user_id"] = str(other_user.id)
        sess["_fresh"] = True
    return test_client


def _post(client: FlaskClient, wish: Wish, action: str = "claim", name: str = "Mormor"):
    return client.post(
        CLAIM_URL.format(token=TOKEN, wish_id=wish.id, action=action),
        data={"guest_name": name},
        follow_redirects=True,
    )


def test_owner_turns_sharing_on_and_off(
    app: Flask, logged_in_client: FlaskClient, sample_wish_list: WishList
) -> None:
    url = f"/api/lists/{sample_wish_list.id}/share"
    path = logged_in_client.post(url).get_json()["path"]
    assert logged_in_client.post(url).get_json()["path"] == path
    assert app.test_client().get(path).status_code == 200

    assert logged_in_client.delete(url).get_json()["path"] is None
    assert app.test_client().get(path).status_code == 404
    assert logged_in_client.post(url).get_json()["path"] != path


@pytest.mark.parametrize("method", ["post", "delete"])
def test_only_owner_can_change_sharing(
    client: FlaskClient, other_client: FlaskClient, shared_wish: Wish, method: str
) -> None:
    url = f"/api/lists/{shared_wish.list_id}/share"
    assert getattr(client, method)(url).status_code == 401
    assert getattr(other_client, method)(url).status_code == 403
    assert shared_wish.wish_list.share_token == TOKEN


def test_archived_list_is_not_available(
    client: FlaskClient, logged_in_client: FlaskClient, shared_wish: Wish
) -> None:
    shared_wish.wish_list.archived_at = datetime.now(timezone.utc)
    db.session.commit()
    assert client.get(f"/delt/{TOKEN}").status_code == 404
    assert _post(client=client, wish=shared_wish).status_code == 404
    url = f"/api/lists/{shared_wish.list_id}/share"
    assert logged_in_client.post(url).status_code == 409


def test_guest_sees_only_the_shared_list(
    client: FlaskClient, sample_user: User, shared_wish: Wish
) -> None:
    other_list = WishList(
        user_id=sample_user.id,
        title="Hemmelig liste",
        expires_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )
    db.session.add(other_list)
    db.session.flush()
    hidden = Wish(user_id=sample_user.id, title="Skjult", list_id=other_list.id)
    db.session.add(hidden)
    shared_wish.url = "javascript:alert(1)"
    db.session.commit()

    response = client.get(f"/delt/{TOKEN}")
    assert shared_wish.title in response.text
    assert "Skjult" not in response.text
    assert "Hemmelig liste" not in response.text
    assert "javascript:" not in response.text
    assert response.headers["Referrer-Policy"] == "same-origin"
    assert "noindex" in response.headers["X-Robots-Tag"]

    _post(client=client, wish=hidden)
    assert db.session.get(GuestClaim, hidden.id) is None


def test_guest_claims_and_undoes_in_the_same_browser(
    app: Flask, client: FlaskClient, shared_wish: Wish
) -> None:
    assert "Du har tatt dette ønsket" in _post(client=client, wish=shared_wish).text

    stranger = app.test_client()
    page = stranger.get(f"/delt/{TOKEN}").text
    assert "Tatt" in page
    assert "Mormor" not in page
    assert (
        "allerede tatt" in _post(client=stranger, wish=shared_wish, name="Onkel").text
    )
    _post(client=stranger, wish=shared_wish, action="unclaim")
    assert db.session.get(GuestClaim, shared_wish.id).guest_name == "Mormor"

    _post(client=client, wish=shared_wish, action="unclaim")
    assert db.session.get(GuestClaim, shared_wish.id) is None


@pytest.mark.parametrize("name", ["", "  ", "A", "x" * 41])
def test_guest_must_give_a_valid_name(
    client: FlaskClient, shared_wish: Wish, name: str
) -> None:
    assert "message-box-error" in _post(client=client, wish=shared_wish, name=name).text
    assert db.session.get(GuestClaim, shared_wish.id) is None


def test_owner_never_sees_guest_claims(
    client: FlaskClient, logged_in_client: FlaskClient, shared_wish: Wish
) -> None:
    _post(client=client, wish=shared_wish)
    user_id = shared_wish.user_id

    page = logged_in_client.get(f"/delt/{TOKEN}").text
    assert "Slik ser gjestene" in page
    assert "Mormor" not in page
    assert "label-green" not in page
    wishes = logged_in_client.post(f"/api/wish/user/{user_id}").get_json()
    assert wishes[0]["claimed"] is False
    assert "Mormor" not in logged_in_client.get(f"/api/wish/{shared_wish.id}").text


def test_owner_cannot_claim_through_the_link(
    logged_in_client: FlaskClient, shared_wish: Wish
) -> None:
    _post(client=logged_in_client, wish=shared_wish)
    assert db.session.get(GuestClaim, shared_wish.id) is None


def test_users_see_guest_claims_and_cannot_claim_the_same_wish(
    client: FlaskClient, other_client: FlaskClient, shared_wish: Wish
) -> None:
    _post(client=client, wish=shared_wish)

    response = other_client.get(f"/delt/{TOKEN}")
    assert response.location == f"/user/{shared_wish.user_id}"
    wishes = other_client.post(f"/api/wish/user/{shared_wish.user_id}").get_json()
    assert wishes[0]["claimed"] is True
    modal = other_client.get(f"/api/wish/{shared_wish.id}").text
    assert "Mormor (gjest)" in modal
    assert "claim_btn" not in modal
    response = other_client.post("/api/claim", data={"claimed_wish_id": shared_wish.id})
    assert response.status_code == 400
    assert shared_wish.claims == []


def test_guest_cannot_claim_a_wish_a_user_has_claimed(
    client: FlaskClient, other_user: User, shared_wish: Wish
) -> None:
    db.session.add(
        ClaimedWish(wish_id=shared_wish.id, user_id=other_user.id, quantity=1)
    )
    db.session.commit()
    assert "allerede tatt" in _post(client=client, wish=shared_wish).text
    assert db.session.get(GuestClaim, shared_wish.id) is None


def test_only_the_guest_who_claimed_sees_a_deleted_wish(
    app: Flask, client: FlaskClient, logged_in_client: FlaskClient, shared_wish: Wish
) -> None:
    _post(client=client, wish=shared_wish)
    shared_wish.deleted_at = datetime.now(timezone.utc)
    db.session.commit()

    page = client.get(f"/delt/{TOKEN}").text
    assert shared_wish.title in page
    assert "har slettet det fra listen" in page
    # The owner may have used the same browser as a guest while testing
    guest_cookie = client.get_cookie("gavmild_guest", path="/delt")
    logged_in_client.set_cookie("gavmild_guest", guest_cookie.value, path="/delt")
    for other in (app.test_client(), logged_in_client):
        assert shared_wish.title not in other.get(f"/delt/{TOKEN}").text

    page = _post(client=client, wish=shared_wish, action="unclaim").text
    assert shared_wish.title not in page
