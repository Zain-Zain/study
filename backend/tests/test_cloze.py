import pytest

from app.generation.cloze import parse_cloze


def test_parse_cloze_valid():
    assert parse_cloze("The {{c1::mitochondria}} makes ATP for the cell") == ["mitochondria"]
    assert parse_cloze("The {{c1::mitochondria}} makes {{c1::ATP}} for the cell") == [
        "mitochondria",
        "ATP",
    ]
    assert parse_cloze("It is {{c1::one two three four five six}} for sure ok") is not None


@pytest.mark.parametrize(
    "text",
    [
        "The mitochondria makes ATP for the cell",  # no span
        "The {{c1::a}} and {{c1::b}} and {{c1::c}} make up the whole thing",  # three spans
        "The {{c1::}} makes ATP for the cell",  # empty span
        "The {{c1::one two three four five six seven}} makes ATP for it",  # span too long
        "{{c1::mitochondria}} makes ATP",  # too few visible words
        "The {{c2::mitochondria}} makes ATP for the cell",  # other markup
        "The {{c1::mitochondria}} makes {{ATP}} for the cell",  # stray markup
        "The {{c1::mitochondria}} makes ATP for the cell }}",  # stray closer
    ],
)
def test_parse_cloze_invalid(text):
    assert parse_cloze(text) is None
