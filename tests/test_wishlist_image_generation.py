import base64
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask
from PIL import Image
from pytest import MonkeyPatch

from app.wishlist.image_generation import IMAGE_MODEL, generate_image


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
        Mock(return_value=client),
    )
    monkeypatch.setitem(app.config, "OPENAI_TOKEN", "test-token")
    app.root_path = str(tmp_path)

    file_path = generate_image(product_name="Test gift", description="A gift")

    assert file_path.endswith(".webp")
    assert generate.call_args.kwargs["model"] == IMAGE_MODEL
    assert IMAGE_MODEL == "gpt-image-2.6-flare"


def test_generate_image_requires_configured_token(app: Flask) -> None:
    app.config["OPENAI_TOKEN"] = None

    with pytest.raises(RuntimeError, match="OPENAI_TOKEN"):
        generate_image(product_name="Test gift", description="A gift")
