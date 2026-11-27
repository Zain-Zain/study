from dataclasses import dataclass

from app.generation.groups import (
    GROUP_MAX_INPUT_TOKENS,
    GROUP_MAX_SLIDES,
    group_targets,
    make_groups,
    slide_generation_text,
)


@dataclass
class S:
    number: int
    text: str = ""
    vision_text: str | None = None
    vision_description: str | None = None


def test_three_slides_one_group():
    groups = make_groups([S(1, "a"), S(2, "b"), S(3, "c")])
    assert len(groups) == 1
    assert (groups[0].first, groups[0].last) == (1, 3)
    assert groups[0].chars == 3


def test_split_by_slide_count():
    groups = make_groups([S(i, "x") for i in range(1, 31)])
    assert [len(g.slides) for g in groups] == [GROUP_MAX_SLIDES, 5]
    assert groups[1].first == 26


def test_split_by_tokens():
    big = "x" * (GROUP_MAX_INPUT_TOKENS * 3 // 2 + 3)
    groups = make_groups([S(1, big), S(2, big), S(3, "y")])
    assert [(g.first, g.last) for g in groups] == [(1, 1), (2, 3)]


def test_empty_slides_skipped():
    groups = make_groups([S(1, "a"), S(2, "  "), S(3, "c")])
    assert [n for n, _ in groups[0].slides] == [1, 3]
    assert make_groups([S(1, "")]) == []


def test_huge_slide_truncated():
    groups = make_groups([S(1, "x" * 100000)])
    assert groups[0].chars == GROUP_MAX_INPUT_TOKENS * 3


def test_vision_text_included():
    s = S(1, "base", "seen text", "a diagram")
    assert slide_generation_text(s) == "base\n\nseen text\n\nPicture: a diagram"
    assert slide_generation_text(S(2, "", None, "pic")) == "Picture: pic"


def test_targets():
    groups = make_groups([S(i, "x" * 100) for i in range(1, 101)])
    assert len(groups) == 4
    targets = group_targets(groups, 20)
    assert all(t >= 1 for t in targets)
    assert abs(sum(targets) - 20) <= len(groups)
    tiny = make_groups([S(1, "x" * 1000)] + [S(i, "y") for i in range(2, 30)])
    assert all(t >= 1 for t in group_targets(tiny, 10))


def test_token_boundary_12000_vs_12001():
    half = GROUP_MAX_INPUT_TOKENS * 3 // 2
    assert len(make_groups([S(1, "x" * half), S(2, "y" * half)])) == 1
    assert len(make_groups([S(1, "x" * half), S(2, "y" * (half + 1))])) == 2
