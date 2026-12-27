from datetime import datetime, timedelta, timezone
from typing import Dict, List

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.auth.models import User, UserPreferences
from app.wishlist.models import ClaimedWish, GuestClaim, Wish, WishList

BUTTON = 'id="only-available"'


@pytest.fixture()
def wishes(app: Flask, sample_user: User, other_user: User) -> List[Wish]:
    """32 wishes from other_user, newest first. The two newest are claimed."""
    db.session.add(UserPreferences.create(user_id=sample_user.id))
    wish_list = WishList(
        user_id=other_user.id,
        title="Bursdag",
        expires_at=datetime(2027, 1, 15, tzinfo=timezone.utc),
    )
    db.session.add(wish_list)
    db.session.commit()
    now = datetime.now(timezone.utc)
    created = [
        Wish(
            user_id=other_user.id,
            list_id=wish_list.id,
            title=f"Ønske {number}",
            description="",
            url="",
            img_url="",
            quantity=1,
            date_created=now - timedelta(hours=number),
        )
        for number in range(32)
    ]
    db.session.add_all(created)
    db.session.commit()
    db.session.add_all(
        [
            ClaimedWish(wish_id=created[0].id, user_id=sample_user.id, quantity=1),
            GuestClaim(wish_id=created[1].id, guest_name="Mormor", guest_key="t" * 43),
        ]
    )
    db.session.commit()
    return created


def _titles(client: FlaskClient, data: Dict[str, str]) -> List[str]:
    response = client.post("/api/wish/all", data=data)
    return [wish["title"] for wish in response.get_json()]


def test_front_page_fills_up_with_available_wishes(
    logged_in_client: FlaskClient, wishes: List[Wish]
) -> None:
    everything = _titles(client=logged_in_client, data={"only_available": "false"})
    available = _titles(client=logged_in_client, data={"only_available": "true"})
    assert everything == [f"Ønske {number}" for number in range(30)]
    assert available == [f"Ønske {number}" for number in range(2, 32)]


def test_button_is_only_on_pages_that_show_claims(
    monkeypatch: pytest.MonkeyPatch,
    logged_in_client: FlaskClient,
    wishes: List[Wish],
    sample_user: User,
    other_user: User,
) -> None:
    # The birthday query uses MariaDB functions that SQLite does not have
    monkeypatch.setattr(User, "upcoming_birthdays", lambda: [])
    assert BUTTON in logged_in_client.get("/").text
    assert BUTTON in logged_in_client.get(f"/user/{other_user.id}").text
    assert BUTTON not in logged_in_client.get(f"/user/{sample_user.id}").text
    assert BUTTON not in logged_in_client.get("/claimed").text

    sample_user.preferences.show_claims = False
    db.session.commit()
    assert BUTTON not in logged_in_client.get("/").text
