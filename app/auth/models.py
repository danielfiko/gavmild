import secrets
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Dict, List

from flask import current_app, url_for
from flask_login import UserMixin
from sqlalchemy import ForeignKey, desc, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from user_agents import parse

from app import db, login_manager
from app.constants import ABBREVIATED_NORWEGIAN_MONTHS

if TYPE_CHECKING:
    from app.telegram.models import ReportedLink, TelegramUser
    from app.webauthn.models import WebauthnCredential
    from app.wishlist.models import ClaimedWish, Wish, WishList


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class User(db.Model, UserMixin):
    id: Mapped[int] = mapped_column(db.Integer, primary_key=True)
    date_created: Mapped[datetime] = mapped_column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )
    username: Mapped[str] = mapped_column(db.String(20), nullable=False, unique=True)
    password: Mapped[str] = mapped_column(db.String(90), nullable=False)
    email: Mapped[str] = mapped_column(db.String(90), unique=True)
    date_of_birth: Mapped[datetime] = mapped_column(db.DateTime, nullable=False)
    first_name: Mapped[str] = mapped_column(db.String(50), nullable=False)
    last_name: Mapped[str] = mapped_column(db.String(50))
    force_pw_change: Mapped[bool] = mapped_column(db.Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(db.Boolean, default=False)

    # Relationships
    wishes: Mapped[List["Wish"]] = relationship(back_populates="user")
    claimed_wishes: Mapped[List["ClaimedWish"]] = relationship(back_populates="user")
    chat_user: Mapped["TelegramUser"] = relationship(back_populates="user")
    reported_links: Mapped[List["ReportedLink"]] = relationship(back_populates="user")
    preferences: Mapped["UserPreferences"] = relationship(back_populates="user")
    password_reset_tokens: Mapped[List["PasswordResetToken"]] = relationship(
        back_populates="user"
    )
    lists: Mapped[List["WishList"]] = relationship(back_populates="user")
    webauthn_credentials: Mapped[List["WebauthnCredential"]] = relationship(
        back_populates="user"
    )
    logins: Mapped[List["UserLogin"]] = relationship(back_populates="user")
    # Joined, because the menu shows the picture of every user on every page
    profile_picture: Mapped["ProfilePicture | None"] = relationship(
        back_populates="user", lazy="joined", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} username={self.username!r}>"

    def tojson(self):
        return {"id": self.id, "username": self.username}

    def get_first_name(self):
        return self.first_name

    @property
    def profile_picture_url(self) -> str | None:
        """Address of the user's picture, or None if the initial should be shown."""
        if self.profile_picture is None:
            return None
        return url_for(
            "auth.profile_picture",
            user_id=self.id,
            v=self.profile_picture.version,
        )

    @property
    def birthday(self) -> str:
        """Day and short month, without the year."""
        month: str = ABBREVIATED_NORWEGIAN_MONTHS[self.date_of_birth.month]
        return f"{self.date_of_birth.day}. {month}"

    @classmethod
    def create(
        cls,
        first_name: str,
        last_name: str,
        email: str,
        hashed_password: str,
        date_of_birth: datetime,
        username: str,
    ) -> "User":
        user = cls()
        user.first_name = first_name.title()
        user.last_name = last_name.title()
        user.email = email.casefold()
        user.password = hashed_password
        user.date_of_birth = date_of_birth
        user.username = username
        return user

    @staticmethod
    def upcoming_birthdays() -> List[Dict[str, str | int | None]]:
        start = datetime.now(timezone.utc)
        end = start + timedelta(days=60)

        bday_mmdd = func.month(User.date_of_birth) * 100 + func.day(User.date_of_birth)
        start_mmdd = start.month * 100 + start.day
        end_mmdd = end.month * 100 + end.day

        if start.year == end.year:
            date_condition = (bday_mmdd >= start_mmdd) & (bday_mmdd <= end_mmdd)
        else:
            date_condition = (bday_mmdd >= start_mmdd) | (bday_mmdd <= end_mmdd)

        user_birthdays = db.session.execute(
            db.select(User).where(date_condition).order_by(bday_mmdd)
        ).all()

        if len(user_birthdays) == 0:
            current_app.logger.debug(
                "No upcoming birthdays found in the next 60 days. Finding the next closest birthday."
            )
            user = (
                db.session.execute(
                    db.select(User).where(bday_mmdd >= start_mmdd).order_by(bday_mmdd)
                )
                .scalars()
                .first()
            )

            if user is None:
                current_app.logger.debug(
                    "No birthdays found later this year. Finding the first birthday next year."
                )
                user = (
                    db.session.execute(db.select(User).order_by(bday_mmdd))
                    .scalars()
                    .first()
                )

            if user is None:
                return []

            birthdays = [
                {
                    "id": user.id,
                    "first_name": user.first_name,
                    "profile_picture_url": user.profile_picture_url,
                    "birthday": user.birthday,
                }
            ]
        else:
            birthdays = [
                {
                    "id": u[0].id,
                    "first_name": u[0].first_name,
                    "profile_picture_url": u[0].profile_picture_url,
                    "birthday": u[0].birthday,
                }
                for u in user_birthdays
            ]

        current_app.logger.debug(f"Upcoming birthdays fetched: {len(birthdays)}")
        return birthdays

    def last_login(self):
        result = db.session.execute(
            db.select(UserLogin.user_agent, UserLogin.login_time)
            .where(UserLogin.user_id == self.id)
            .order_by(desc(UserLogin.login_time))
        ).first()
        if result is None:
            return None, None

        user_agent = parse(result.user_agent)
        operating_system = user_agent.os.family
        return result.login_time, operating_system


class ProfilePicture(db.Model):
    user_id: Mapped[int] = mapped_column(
        db.Integer, ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    # The length gives MEDIUMBLOB in MariaDB. Deferred, so that listing users
    # does not load the image data.
    image: Mapped[bytes] = mapped_column(db.LargeBinary(length=2**20), deferred=True)
    # Part of the address, so browsers fetch the image again when it is replaced
    version: Mapped[str] = mapped_column(db.String(16), nullable=False)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="profile_picture")

    def __repr__(self) -> str:
        return f"<ProfilePicture user_id={self.user_id}>"

    def set_image(self, image: bytes) -> None:
        self.image = image
        self.version = secrets.token_urlsafe(8)


class UserPreferences(db.Model):
    user_id: Mapped[int] = mapped_column(
        db.Integer, ForeignKey("user.id"), primary_key=True
    )
    order_users_by: Mapped[str | None] = mapped_column(db.String(20))
    show_claims: Mapped[bool] = mapped_column(db.Boolean, default=True)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="preferences")

    def __repr__(self) -> str:
        return f"<UserPreferences user_id={self.user_id}>"

    @classmethod
    def create(
        cls, user_id: int, order_users_by: str | None = None, show_claims: bool = True
    ) -> "UserPreferences":
        prefs = cls()
        prefs.user_id = user_id
        prefs.order_users_by = order_users_by
        prefs.show_claims = show_claims
        return prefs


class PasswordResetToken(db.Model):
    token_id: Mapped[str] = mapped_column(db.String(10), primary_key=True)
    token: Mapped[str] = mapped_column(db.String(90))
    user_id: Mapped[int] = mapped_column(db.Integer, ForeignKey("user.id"))
    created_at: Mapped[datetime] = mapped_column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )
    expires_at: Mapped[datetime] = mapped_column(db.DateTime)
    used_at: Mapped[datetime | None] = mapped_column(db.DateTime)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="password_reset_tokens")

    def __repr__(self) -> str:
        return f"<PasswordResetToken token_id={self.token_id!r} user_id={self.user_id}>"

    @classmethod
    def create(
        cls, token_id: str, token: str, user_id: int, expires_at: datetime
    ) -> "PasswordResetToken":
        entry = cls()
        entry.token_id = token_id
        entry.token = token
        entry.user_id = user_id
        entry.expires_at = expires_at
        return entry


class UserLogin(db.Model):
    id: Mapped[int] = mapped_column(db.Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(db.Integer, ForeignKey("user.id"), index=True)
    login_type: Mapped[str] = mapped_column(db.String(90))
    login_time: Mapped[datetime] = mapped_column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )
    ip_address: Mapped[str] = mapped_column(db.String(39))
    user_agent: Mapped[str] = mapped_column(db.String(255))
    credential: Mapped[int | None] = mapped_column(
        db.Integer, ForeignKey("webauthn_credential.entry_id"), index=True
    )  # , ondelete="SET NULL"))

    # Relationships
    user: Mapped["User"] = relationship(back_populates="logins")
    webauthn_credential: Mapped["WebauthnCredential"] = relationship(
        back_populates="logins"
    )

    def __repr__(self) -> str:
        return f"<UserLogin id={self.id} user_id={self.user_id}>"

    @classmethod
    def create(
        cls,
        user_id: int,
        login_type: str,
        ip_address: str,
        user_agent: str,
        credential: int | None = None,
    ) -> "UserLogin":
        entry = cls()
        entry.user_id = user_id
        entry.login_type = login_type
        entry.ip_address = ip_address
        entry.user_agent = user_agent
        entry.credential = credential
        return entry
