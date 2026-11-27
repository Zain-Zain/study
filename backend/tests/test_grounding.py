from app.generation.grounding import (
    STOPWORDS,
    check_cards,
    check_quiz,
    check_summary,
    content_words,
    is_duplicate,
    support_for,
    valid_citations,
)
from app.generation.groups import SlideGroup
from app.generation.prompts import (
    GenCard,
    GenCards,
    GenQuestion,
    GenQuiz,
    GenSection,
    GenSummary,
)

GROUP = SlideGroup(
    2,
    3,
    [
        (2, "Mitochondria produce energy through respiration"),
        (3, "Ribosomes build proteins"),
    ],
    80,
)


def card(kind="qa", front="What makes energy?", back="mitochondria", slides=(2,)):
    return GenCard(kind=kind, front=front, back=back, slides=list(slides))


def cards(*cs, existing=()):
    return check_cards(GenCards(cards=list(cs)), GROUP, list(existing))


def question(**kw):
    base = {
        "stem": "Which organelle produces energy?",
        "options": ["Mitochondria", "Ribosome", "Nucleus", "Golgi"],
        "correct_index": 0,
        "explanation": "Mitochondria produce energy",
        "difficulty": "easy",
        "slides": [2],
    }
    base.update(kw)
    return GenQuestion(**base)


def test_content_words():
    assert "the" in STOPWORDS
    assert content_words("The Cat and a dog, 42!") == {"cat", "dog"}


def test_citations_filtered():
    assert valid_citations([9, 3, 2, 3], GROUP) == [3, 2]
    kept, drops = cards(card(slides=(2, 9)))
    assert kept[0].source_slides == [2]
    kept, drops = cards(card(slides=(9,)))
    assert kept == [] and drops.citation == 1


def test_support_threshold():
    assert support_for("alpha beta", ["alpha gamma"]) == "supported"  # exactly 0.5
    assert support_for("alpha beta gamma", ["alpha"]) == "weak"
    assert support_for("the and", ["x"]) == "supported"


def test_support_in_cards():
    kept, _ = cards(
        card(back="mitochondria respiration"),
        card(front="Other q?", back="zebra giraffe"),
    )
    assert [k.support for k in kept] == ["supported", "weak"]


def test_duplicate_threshold():
    base = ["alpha", "bravo", "charlie", "delta"]
    five = " ".join(base + ["echo"])
    four_plus_other = " ".join(base + ["foxtrot"])  # 4 shared of 6 -> 0.67
    assert not is_duplicate(four_plus_other, [five])
    assert is_duplicate(" ".join(base), [five])  # 4/5 = 0.8


def test_duplicate_just_below():
    # 15 shared of 19 = 0.789, just under the line
    shared = [f"term{chr(97 + i)}" for i in range(15)]
    a = " ".join(shared + ["aaa1", "aaa2"])
    b = " ".join(shared + ["bbb1", "bbb2"])
    assert not is_duplicate(a, [b])  # 15/19 = 0.789
    c = " ".join(shared + ["aaa1"])
    assert is_duplicate(c, [a])  # 16/17 > 0.8


def test_duplicate_against_existing_and_batch():
    kept, drops = cards(
        card(front="Define mitochondria function"),
        existing=["define mitochondria function"],
    )
    assert kept == [] and drops.duplicate == 1
    kept, drops = cards(
        card(front="Define ribosome role"), card(front="Define ribosome role?")
    )
    assert len(kept) == 1 and drops.duplicate == 1


def test_cloze_rules():
    good = card("cloze", "{{c1::Mitochondria}} produce energy for the cell", "")
    bad = card("cloze", "no hidden part in this sentence", "")
    short = card("cloze", "{{c1::Mitochondria}} produce", "")
    kept, drops = cards(good, bad, short)
    assert len(kept) == 1 and drops.cloze == 2
    assert kept[0].support == "supported"


def test_shape_drops():
    kept, drops = cards(
        card(back="  "), card(front=" "), card(front="x" * 2001), card(back="y" * 4001)
    )
    assert kept == [] and drops.shape == 4
    kept, _ = cards(card("cloze", "{{c1::Ribosomes}} build the proteins here", ""))
    assert len(kept) == 1


def test_quiz_ok_and_drops():
    gen = GenQuiz(
        questions=[
            question(),
            question(stem="Three?", options=["a", "b", "c"]),
            question(stem="Dups?", options=["A", "a ", "c", "d"]),
            question(stem="Index?", correct_index=4),
            question(stem="Cites?", slides=[9]),
            question(stem="Which organelle produces energy?"),
        ]
    )
    kept, drops = check_quiz(gen, GROUP)
    assert len(kept) == 1 and kept[0].support == "supported"
    assert drops.shape == 3 and drops.citation == 1 and drops.duplicate == 1


def test_quiz_empty_fields_and_unsupported():
    kept, drops = check_quiz(
        GenQuiz(questions=[question(explanation=" "), question(stem=" ")]), GROUP
    )
    assert kept == [] and drops.shape == 2
    kept, drops = check_quiz(
        GenQuiz(
            questions=[
                question(options=["zebra", "b", "c", "d"], explanation="giraffe")
            ]
        ),
        GROUP,
    )
    assert kept == [] and drops.unsupported == 1


def test_summary():
    gen = GenSummary(
        sections=[
            GenSection(heading="Ok", points=["p", " "], slides=[2, 9]),
            GenSection(heading="No slides", points=["p"], slides=[9]),
            GenSection(heading="No points", points=[" "], slides=[2]),
            GenSection(heading="  ", points=["p"], slides=[2]),
        ]
    )
    assert check_summary(gen, GROUP) == [
        {"heading": "Ok", "points": ["p"], "slides": [2]}
    ]


def test_summary_blank_heading_dropped():
    gen = GenSummary(sections=[GenSection(heading="   ", points=["p"], slides=[2])])
    assert check_summary(gen, GROUP) == []


def test_weak_quiz_question_dropped_and_counted():
    kept, drops = check_quiz(
        GenQuiz(
            questions=[
                question(options=["zebra", "b", "c", "d"], explanation="giraffe"),
                question(stem="Another energy question?"),
            ]
        ),
        GROUP,
    )
    assert [q.stem for q in kept] == ["Another energy question?"]
    assert drops.unsupported == 1
    assert cards()[1].unsupported == 0


def test_cloze_numbering_normalised():
    two = card("cloze", "{{c1::Mitochondria}} produce {{c2::energy}} for the cell", "")
    kept, drops = cards(two)
    assert drops.cloze == 0
    assert kept[0].front == "{{c1::Mitochondria}} produce {{c1::energy}} for the cell"
