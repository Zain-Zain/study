from app.generation.groups import SlideGroup
from app.generation.prompts import (
    GROUNDING_SYSTEM,
    cards_messages,
    quiz_messages,
    summary_messages,
    system_blocks,
)


def test_system_blocks():
    group = SlideGroup(3, 4, [(3, "alpha"), (4, "beta")], 9)
    blocks = system_blocks(group)
    assert len(blocks) == 2
    assert blocks[0] == {"type": "text", "text": GROUNDING_SYSTEM}
    assert "cache_control" not in blocks[0]
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}
    assert '<slide n="3">\nalpha\n</slide>' in blocks[1]["text"]
    assert '<slide n="4">' in blocks[1]["text"]


def test_cards_message():
    text = cards_messages(7, "cloze")[0]["content"]
    assert "Write about 7 flashcards" in text
    assert "Kinds: cloze." in text
    assert 'Write only cloze cards (kind "cloze").' in text


def test_grounding_system_rules():
    assert "n attribute" in GROUNDING_SYSTEM
    assert "Use only the slides provided" in GROUNDING_SYSTEM
    assert "titles, agendas" in GROUNDING_SYSTEM


def test_quiz_and_summary_messages():
    assert "exactly 4 options" in quiz_messages(5)[0]["content"]
    assert summary_messages()[0]["role"] == "user"
