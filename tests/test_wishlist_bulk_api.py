from datetime import datetime, timezone

import pytest
from flask.testing import FlaskClient

from app import db
from app.auth.models import User
from app.wishlist.models import ClaimedWish, Wish, WishList


def _make_wish(owner: User, title: str) -> Wish:
    wish = Wish(
        user_id=owner.id,
        title=title,
        description="",
        quantity=1,
        url="",
        img_url="/static/img/gift.png",
        desired=False,
    )
    db.session.add(wish)
    db.session.commit()
    return wish


def test_deleted_wishes_can_be_restored_with_claims(
    logged_in_client: FlaskClient, sample_user: User, other_user: User
) -> None:
    wishes = [_make_wish(owner=sample_user, title=title) for title in ("A", "B")]
    ids = [wish.id for wish in wishes]
    db.session.add(ClaimedWish(wish_id=ids[0], user_id=other_user.id, quantity=1))
    db.session.commit()

    response = logged_in_client.post("/api/wishes/delete", json={"wish_ids": ids})
    assert response.status_code == 200
    assert all(wish.deleted_at is not None for wish in wishes)

    response = logged_in_client.post("/api/wishes/restore", json={"wish_ids": ids})
    assert response.status_code == 200
    assert all(wish.deleted_at is None for wish in wishes)
    assert db.session.get(ClaimedWish, (ids[0], other_user.id)) is not None


@pytest.mark.parametrize("action", ["delete", "restore", "move"])
def test_nothing_changes_when_one_wish_belongs_to_someone_else(
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
    action: str,
) -> None:
    own = _make_wish(owner=sample_user, title="Own")
    other = _make_wish(owner=other_user, title="Other")
    list_ids = (own.list_id, other.list_id)
    destination = WishList(
        user_id=sample_user.id, title="New", expires_at=datetime.now(timezone.utc)
    )
    db.session.add(destination)
    db.session.commit()

    response = logged_in_client.post(
        f"/api/wishes/{action}",
        json={
            "wish_ids": [own.id, other.id],
            "destination_list_id": destination.id,
        },
    )

    assert response.status_code == 403
    assert own.deleted_at is None and other.deleted_at is None
    assert (own.list_id, other.list_id) == list_ids


def test_move_wishes(
    logged_in_client: FlaskClient, sample_user: User, sample_wish_list: WishList
) -> None:
    wishes = [_make_wish(owner=sample_user, title=title) for title in ("A", "B")]

    response = logged_in_client.post(
        "/api/wishes/move",
        json={
            "wish_ids": [wish.id for wish in wishes],
            "destination_list_id": sample_wish_list.id,
        },
    )

    assert response.status_code == 200
    assert {wish.list_id for wish in wishes} == {sample_wish_list.id}


def test_move_is_rejected_for_other_and_archived_lists(
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
    sample_wish_list: WishList,
) -> None:
    wish = _make_wish(owner=sample_user, title="A")
    list_id_before = wish.list_id
    other_list = WishList(
        user_id=other_user.id, title="Other", expires_at=datetime.now(timezone.utc)
    )
    db.session.add(other_list)
    sample_wish_list.archived_at = datetime.now(timezone.utc)
    db.session.commit()

    for list_id, status in ((other_list.id, 403), (sample_wish_list.id, 400)):
        response = logged_in_client.post(
            "/api/wishes/move",
            json={"wish_ids": [wish.id], "destination_list_id": list_id},
        )
        assert response.status_code == status
    assert wish.list_id == list_id_before


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({}, 400),
        ({"wish_ids": []}, 400),
        ({"wish_ids": ["1"]}, 400),
        ({"wish_ids": [999]}, 404),
    ],
)
def test_invalid_wish_ids(
    logged_in_client: FlaskClient, payload: dict, status: int
) -> None:
    response = logged_in_client.post("/api/wishes/delete", json=payload)
    assert response.status_code == status
