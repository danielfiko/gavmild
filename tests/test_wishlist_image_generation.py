import base64
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask
from PIL import Image
from pytest import MonkeyPatch

from app import db
from app.auth.models import User
from app.wishlist.image_generation import IMAGE_MODEL, generate_image
from app.wishlist.jobs import _generate_for_missing_images
from app.wishlist.models import Wish, WishList


def _test_image_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color="white").save(buffer, format="WEBP")
    return buffer.getvalue()


def test_generate_image_uses_supported_model(
    app: Flask,
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    encoded_image = base64.b64encode(_test_image_bytes()).decode()
    generate = Mock(
        return_value=SimpleNamespace(data=[SimpleNamespace(b64_json=encoded_image)])
    )
    client = SimpleNamespace(images=SimpleNamespace(generate=generate))
    monkeypatch.setattr(
        "app.wishlist.image_generation.OpenAI",
        openai_client := Mock(return_value=client),
    )
    monkeypatch.setitem(app.config, "OPENAI_TOKEN", "test-token")
    app.root_path = str(tmp_path)

    file_path = generate_image(product_name="Test gift", description="A gift")

    assert file_path.endswith(".webp")
    assert generate.call_args.kwargs["model"] == IMAGE_MODEL
    assert IMAGE_MODEL == "gpt-image-2.6-flare"
    assert generate.call_count == 1
    assert openai_client.call_args.kwargs["max_retries"] == 0


def test_generate_image_requires_configured_token(app: Flask) -> None:
    app.config["OPENAI_TOKEN"] = None

    with pytest.raises(RuntimeError, match="OPENAI_TOKEN"):
        generate_image(product_name="Test gift", description="A gift")


def test_scheduled_generation_records_cooldown_after_failure(
    app: Flask,
    sample_user: User,
    sample_wish_list: WishList,
    monkeypatch: MonkeyPatch,
) -> None:
    wish = Wish(
        user_id=sample_user.id,
        list_id=sample_wish_list.id,
        title="Rate limited wish",
        quantity=1,
        img_url="https://gavmild.dfiko.no/static/img/gift-default.png",
    )
    db.session.add(wish)
    db.session.commit()
    replace_image = Mock(side_effect=RuntimeError("429"))
    monkeypatch.setattr("app.wishlist.jobs._replace_image", replace_image)

    _generate_for_missing_images()
    _generate_for_missing_images()

    db.session.refresh(wish)
    assert replace_image.call_count == 1
    assert wish.img_generation_attempted_at is not None
