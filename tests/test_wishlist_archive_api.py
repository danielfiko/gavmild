from datetime import datetime, timedelta, timezone

from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.auth.models import User
from app.wishlist.models import ClaimedWish, Wish, WishList


def _make_wish(
    owner: User,
    wish_list: WishList,
    title: str = "Test wish",
) -> Wish:
    wish = Wish(
        user_id=owner.id,
        list_id=wish_list.id,
        title=title,
        description="Description",
        quantity=1,
        url="https://example.com/product",
        img_url="/static/img/gift-default.png",
        desired=False,
    )
    db.session.add(wish)
    db.session.commit()
    return wish


def test_claimed_wishes_remain_visible_after_archive(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    archived_list = WishList(
        user_id=other_user.id,
        title="Archived event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    db.session.add(archived_list)
    db.session.commit()
    wish = _make_wish(owner=other_user, wish_list=archived_list)
    db.session.add(
        ClaimedWish(
            wish_id=wish.id,
            user_id=sample_user.id,
            quantity=1,
            status="given",
        )
    )
    db.session.commit()

    response = logged_in_client.post("/api/wish/claimed")

    assert response.status_code == 200
    assert response.json[0]["id"] == wish.id
    assert response.json[0]["list_archived"] is True
    assert response.json[0]["claim_status"] == "given"


def test_deleted_claimed_wishes_remain_visible_and_are_marked_deleted(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    wish_list = WishList(
        user_id=other_user.id,
        title="Active event",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.session.add(wish_list)
    db.session.commit()
    wish = _make_wish(owner=other_user, wish_list=wish_list, title="Deleted wish")
    wish.deleted_at = datetime.now(timezone.utc)
    db.session.add(
        ClaimedWish(
            wish_id=wish.id,
            user_id=sample_user.id,
            quantity=1,
            status="purchased",
        )
    )
    db.session.commit()

    response = logged_in_client.post("/api/wish/claimed")

    assert response.status_code == 200
    assert response.json[0]["id"] == wish.id
    assert response.json[0]["deleted"] is True
    assert response.json[0]["claim_status"] == "purchased"


def test_claimed_wishes_are_sorted_by_most_recent_claim(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    wish_list = WishList(
        user_id=other_user.id,
        title="Active event",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.session.add(wish_list)
    db.session.commit()
    older_wish = _make_wish(owner=other_user, wish_list=wish_list, title="Older claim")
    newer_wish = _make_wish(owner=other_user, wish_list=wish_list, title="Newer claim")
    db.session.add_all(
        [
            ClaimedWish(
                wish_id=older_wish.id,
                user_id=sample_user.id,
                quantity=1,
                date=datetime.now(timezone.utc) - timedelta(days=1),
            ),
            ClaimedWish(
                wish_id=newer_wish.id,
                user_id=sample_user.id,
                quantity=1,
                date=datetime.now(timezone.utc),
            ),
        ]
    )
    db.session.commit()

    response = logged_in_client.post("/api/wish/claimed")

    assert response.status_code == 200
    assert [wish["id"] for wish in response.json] == [newer_wish.id, older_wish.id]


def test_claimer_can_unclaim_archived_wish(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    archived_list = WishList(
        user_id=other_user.id,
        title="Archived event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    db.session.add(archived_list)
    db.session.commit()
    wish = _make_wish(owner=other_user, wish_list=archived_list)
    db.session.add(ClaimedWish(wish_id=wish.id, user_id=sample_user.id, quantity=1))
    db.session.commit()

    response = logged_in_client.post(
        "/api/claim",
        data={"claimed_wish_id": str(wish.id)},
    )

    assert response.status_code == 302
    assert db.session.get(ClaimedWish, (wish.id, sample_user.id)) is None


def test_new_claim_is_blocked_for_archived_wish(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    archived_list = WishList(
        user_id=other_user.id,
        title="Archived event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    db.session.add(archived_list)
    db.session.commit()
    wish = _make_wish(owner=other_user, wish_list=archived_list)

    response = logged_in_client.post(
        "/api/claim",
        data={"claimed_wish_id": str(wish.id)},
    )

    assert response.status_code == 409
    assert db.session.get(ClaimedWish, (wish.id, sample_user.id)) is None


def test_claimer_can_update_status_after_archive(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    archived_list = WishList(
        user_id=other_user.id,
        title="Archived event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    db.session.add(archived_list)
    db.session.commit()
    wish = _make_wish(owner=other_user, wish_list=archived_list)
    db.session.add(ClaimedWish(wish_id=wish.id, user_id=sample_user.id, quantity=1))
    db.session.commit()

    response = logged_in_client.post(
        f"/api/wishes/{wish.id}/claim-status",
        json={"status": "purchased"},
    )

    assert response.status_code == 200
    claim = db.session.get(ClaimedWish, (wish.id, sample_user.id))
    assert claim.status == "purchased"


def test_reuse_list_copies_unclaimed_wishes_without_claims(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    source = WishList(
        user_id=sample_user.id,
        title="Old birthday",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    destination = WishList(
        user_id=sample_user.id,
        title="Next birthday",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.session.add_all([source, destination])
    db.session.commit()
    free_wish = _make_wish(sample_user, source, title="Free")
    claimed_wish = _make_wish(sample_user, source, title="Claimed")
    db.session.add(
        ClaimedWish(
            wish_id=claimed_wish.id,
            user_id=other_user.id,
            quantity=1,
        )
    )
    db.session.commit()

    response = logged_in_client.post(
        f"/api/lists/{source.id}/reuse",
        json={"destination_list_id": destination.id},
    )

    assert response.status_code == 200
    assert response.json["copied_count"] == 1
    copies = (
        db.session.execute(db.select(Wish).where(Wish.list_id == destination.id))
        .scalars()
        .all()
    )
    assert [copy.title for copy in copies] == [free_wish.title]
    assert copies[0].claims == []


def test_reuse_list_copies_only_selected_claimed_wishes_without_claim(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    source = WishList(
        user_id=sample_user.id,
        title="Old event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=8),
        archived_at=datetime.now(timezone.utc),
    )
    destination = WishList(
        user_id=sample_user.id,
        title="Next event",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.session.add_all([source, destination])
    db.session.commit()
    selected_wish = _make_wish(sample_user, source, title="Selected")
    _make_wish(sample_user, source, title="Not selected")
    db.session.add(
        ClaimedWish(
            wish_id=selected_wish.id,
            user_id=other_user.id,
            quantity=1,
        )
    )
    db.session.commit()

    response = logged_in_client.post(
        f"/api/lists/{source.id}/reuse",
        json={
            "destination_list_id": destination.id,
            "wish_ids": [selected_wish.id],
            "include_claimed": True,
        },
    )

    assert response.status_code == 200
    assert response.json["copied_count"] == 1
    copy = db.session.execute(
        db.select(Wish).where(Wish.list_id == destination.id)
    ).scalar_one()
    assert copy.title == "Selected"
    assert copy.claims == []
    assert db.session.get(ClaimedWish, (selected_wish.id, other_user.id)) is not None


def test_extend_reopens_recent_list_for_seven_more_days(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
) -> None:
    wish_list = WishList(
        user_id=sample_user.id,
        title="Recent event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=20),
        archived_at=datetime.now(timezone.utc),
    )
    db.session.add(wish_list)
    db.session.commit()

    response = logged_in_client.post(
        f"/api/lists/{wish_list.id}/action",
        json={"action": "extend"},
    )

    assert response.status_code == 200
    db.session.refresh(wish_list)
    assert wish_list.archived_at is None
    archive_delay = wish_list.archive_at - datetime.now(timezone.utc)
    assert timedelta(days=6) <= archive_delay <= timedelta(days=8)


def test_restore_keeps_old_list_visible_for_seven_more_days(
    app: Flask,
    logged_in_client: FlaskClient,
    sample_user: User,
) -> None:
    wish_list = WishList(
        user_id=sample_user.id,
        title="Old event",
        expires_at=datetime.now(timezone.utc) - timedelta(days=20),
        archived_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    db.session.add(wish_list)
    db.session.commit()

    response = logged_in_client.post(
        f"/api/lists/{wish_list.id}/action",
        json={"action": "restore"},
    )

    assert response.status_code == 200
    db.session.refresh(wish_list)
    assert wish_list.archived_at is None
    archive_delay = wish_list.archive_at - datetime.now(timezone.utc)
    assert timedelta(days=6) <= archive_delay <= timedelta(days=8)


def test_add_wish_requires_active_list(
    logged_in_client: FlaskClient,
    sample_user: User,
) -> None:
    active_list = db.session.execute(
        db.select(WishList).where(WishList.user_id == sample_user.id)
    ).scalar_one()
    active_list.archived_at = datetime.now(timezone.utc)
    db.session.commit()

    response = logged_in_client.post(
        "/api/add",
        data={
            "wish_title": "Orphan wish",
            "quantity": "1",
            "desired": "",
            "wish_url": "",
            "wish_img_url": "",
        },
    )

    assert response.status_code == 409
    assert response.json["error"] == "Opprett en aktiv ønskeliste først."
    assert db.session.execute(db.select(Wish)).scalars().all() == []


def test_add_wish_cannot_reference_another_users_list(
    logged_in_client: FlaskClient,
    sample_user: User,
    other_user: User,
) -> None:
    other_list = db.session.execute(
        db.select(WishList).where(WishList.user_id == other_user.id)
    ).scalar_one()

    response = logged_in_client.post(
        "/api/add",
        data={
            "wish_title": "Wrong owner wish",
            "quantity": "1",
            "list_id": str(other_list.id),
            "desired": "",
            "wish_url": "",
            "wish_img_url": "",
        },
    )

    assert response.status_code == 400
    assert "list_id" not in response.get_data(as_text=True)
    assert db.session.execute(db.select(Wish)).scalars().all() == []
