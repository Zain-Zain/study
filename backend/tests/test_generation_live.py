from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.db import make_engine, run_migrations
from app.generation.grounding import check_cards, check_quiz
from app.generation.groups import make_groups
from app.generation.prompts import (
    GenCards,
    GenQuiz,
    cards_messages,
    quiz_messages,
    system_blocks,
)
from app.models import AiUsage
from app.services.generation import (
    GENERATION_EFFORT,
    GENERATION_MAX_TOKENS,
    GENERATION_TIMEOUT_S,
    _input_tokens,
)
from app.services.users import ensure_local_user

pytestmark = pytest.mark.live

SLIDE_TEXTS = [
    (
        "Binary search\n"
        "- finds a target in a sorted array\n"
        "- compare the target with the middle element\n"
        "- if the target is smaller, keep only the left half\n"
        "- if the target is larger, keep only the right half\n"
        "- repeat until the target is found or the range is empty"
    ),
    (
        "Running time\n"
        "- each step halves the search range\n"
        "- worst case takes about log2(n) comparisons\n"
        "- so binary search runs in O(log n) time\n"
        "- linear search needs O(n) comparisons in the worst case\n"
        "- the array must already be sorted, sorting costs O(n log n)"
    ),
    (
        "Common mistakes\n"
        "- computing the middle as (low + high) / 2 can overflow in fixed width integers\n"
        "- use low + (high - low) / 2 instead\n"
        "- an off by one error in the loop condition can loop forever\n"
        "- binary search on an unsorted array gives wrong answers"
    ),
]


def fake_slides():
    return [
        SimpleNamespace(number=i, text=t, vision_text=None, vision_description=None)
        for i, t in enumerate(SLIDE_TEXTS, 1)
    ]


def test_live_generation(tmp_path):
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
        groups = make_groups(fake_slides())
        assert len(groups) == 1
        group = groups[0]

        with factory() as db:
            user = ensure_local_user(db, settings.user_monthly_budget_usd)
            card_msgs = cards_messages(target=4, kinds="mixed")
            cards = service.parse(
                db,
                user=user,
                operation="generate_cards",
                lecture_id=None,
                system=system_blocks(group),
                messages=card_msgs,
                output_format=GenCards,
                max_tokens=GENERATION_MAX_TOKENS,
                effort=GENERATION_EFFORT,
                estimated_input_tokens=_input_tokens(group, card_msgs),
                timeout_s=GENERATION_TIMEOUT_S,
                cache_prefix=True,
            )
            quiz_msgs = quiz_messages(target=3)
            quiz = service.parse(
                db,
                user=user,
                operation="generate_quiz",
                lecture_id=None,
                system=system_blocks(group),
                messages=quiz_msgs,
                output_format=GenQuiz,
                max_tokens=GENERATION_MAX_TOKENS,
                effort=GENERATION_EFFORT,
                estimated_input_tokens=_input_tokens(group, quiz_msgs),
                timeout_s=GENERATION_TIMEOUT_S,
                cache_prefix=True,
            )

        kept_cards, card_drops = check_cards(cards, group, [])
        kept_qs, quiz_drops = check_quiz(quiz, group)

        with factory() as fresh:
            rows = list(fresh.scalars(select(AiUsage).order_by(AiUsage.id)))
        total = Decimal(0)
        for row in rows:
            total += row.cost_usd
            print(
                f"live usage {row.operation}: in={row.input_tokens} out={row.output_tokens} "
                f"cache_write={row.cache_creation_input_tokens} "
                f"cache_read={row.cache_read_input_tokens} cost=${row.cost_usd}"
            )
        print(f"live total cost: ${total}")
        print(f"cards kept {len(kept_cards)}/{len(cards.cards)}, drops={card_drops}")
        for c in kept_cards:
            print(f"  [{c.type}/{c.support}] {c.front!r} slides={c.source_slides}")
        print(f"questions kept {len(kept_qs)}/{len(quiz.questions)}, drops={quiz_drops}")
        for q in kept_qs:
            print(f"  [{q.support}] {q.stem!r} slides={q.source_slides}")

        assert len(kept_cards) >= 1
        assert len(kept_qs) >= 1
        for item in [*kept_cards, *kept_qs]:
            assert item.source_slides
            assert all(1 <= n <= 3 for n in item.source_slides)
        assert len(rows) == 2
    finally:
        engine.dispose()
