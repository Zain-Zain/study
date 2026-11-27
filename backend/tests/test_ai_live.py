import io
from decimal import Decimal

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.ai import pricing
from app.ai.prompts import SLIDE_VISION_SYSTEM, SlideReading, slide_vision_messages
from app.ai.service import AnthropicService
from app.core.config import Settings
from app.db import make_engine, run_migrations
from app.models import AiUsage
from app.services.users import ensure_local_user

pytestmark = pytest.mark.live


def synthetic_slide() -> bytes:
    img = Image.new("RGB", (1280, 720), "white")
    draw = ImageDraw.Draw(img)
    try:
        big = ImageFont.load_default(size=72)
        small = ImageFont.load_default(size=40)
    except TypeError:
        big = small = ImageFont.load_default()
    draw.text((80, 120), "Gradient Descent", fill="black", font=big)
    draw.text((80, 300), "theta = theta - alpha * dJ/dtheta", fill="black", font=small)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_live_slide_reading(tmp_path):
    real = Settings()  # reads backend/.env; the key is never printed
    if real.anthropic_api_key is None:
        pytest.skip("no ANTHROPIC_API_KEY in backend/.env")
    settings = real.model_copy(update={"database_url": f"sqlite:///{tmp_path}/live.db"})
    run_migrations(settings.database_url)
    engine = make_engine(settings.database_url)
    factory = sessionmaker(engine, expire_on_commit=False)
    try:
        service = AnthropicService(settings, factory)
        assert service.configured
        with factory() as db:
            user = ensure_local_user(db, settings.user_monthly_budget_usd)
            result = service.parse(
                db,
                user=user,
                operation="read_slide",
                lecture_id=None,
                system=SLIDE_VISION_SYSTEM,
                messages=slide_vision_messages(synthetic_slide(), "Gradient Descent"),
                output_format=SlideReading,
                max_tokens=1000,
                effort="low",
                estimated_input_tokens=pricing.image_tokens(1280, 720) + 100,
            )
        assert isinstance(result, SlideReading)
        assert "gradient" in result.text.lower()
        with factory() as fresh:
            row = fresh.scalars(select(AiUsage)).one()
        print(f"live usage: in={row.input_tokens} out={row.output_tokens} cost=${row.cost_usd}")
        assert row.status == "ok"
        assert row.input_tokens > 0
        assert Decimal(0) < row.cost_usd < Decimal("0.002")
    finally:
        engine.dispose()
