import pytest

from app.generators.wordsearch import (
    ALL_DIRECTIONS,
    DELTAS,
    count_occurrences,
    directions_for_grade,
    generate_wordsearch,
    word_at,
)

WORD_SETS = [
    ["KATT", "HUND", "FISK", "HEST"],
    ["ÆRE", "ØYE", "SKÅL", "BÅT", "KJØKKEN"],
    ["sol", "måne", "stjerne", "himmel", "sky", "regn"],
]
DIRECTION_SETS = [("E", "S"), ("E", "S", "SE"), ALL_DIRECTIONS]


def _found_anywhere(grid, word) -> bool:
    """Independent search: does `word` read out in any of the 8 directions?"""
    rows, cols = len(grid), len(grid[0])
    for r in range(rows):
        for c in range(cols):
            for dr, dc in DELTAS.values():
                end_r, end_c = r + dr * (len(word) - 1), c + dc * (len(word) - 1)
                if 0 <= end_r < rows and 0 <= end_c < cols:
                    if "".join(grid[r + dr * i][c + dc * i] for i in range(len(word))) == word:
                        return True
    return False


def test_every_word_findable_across_200_seeds():
    for seed in range(200):
        words = WORD_SETS[seed % len(WORD_SETS)]
        directions = DIRECTION_SETS[seed % len(DIRECTION_SETS)]
        ws = generate_wordsearch(words, seed=seed, directions=directions)
        size = len(ws.grid)
        assert all(len(row) == size for row in ws.grid)
        assert [p.word for p in ws.solution] == ws.words
        for placement in ws.solution:
            assert word_at(ws.grid, placement) == placement.word
            assert placement.direction in directions
            assert _found_anywhere(ws.grid, placement.word)
        for word in ws.words:
            assert _found_anywhere(ws.grid, word)


def test_no_accidental_extra_copies():
    for seed in range(50):
        ws = generate_wordsearch(WORD_SETS[0], seed=seed, directions=ALL_DIRECTIONS)
        for word in ws.words:
            assert count_occurrences(ws.grid, word) == 1


def test_same_seed_same_puzzle():
    a = generate_wordsearch(WORD_SETS[1], seed=5)
    b = generate_wordsearch(WORD_SETS[1], seed=5)
    c = generate_wordsearch(WORD_SETS[1], seed=6)
    assert a == b
    assert a.grid != c.grid


def test_words_normalized_and_deduplicated():
    ws = generate_wordsearch(["katt", "KATT", "  hund "], seed=1)
    assert ws.words == ["KATT", "HUND"]


def test_every_cell_is_one_uppercase_letter():
    ws = generate_wordsearch(WORD_SETS[1], seed=2)
    assert all(len(cell) == 1 and cell.isalpha() and cell == cell.upper() for row in ws.grid for cell in row)


def test_explicit_size_respected():
    ws = generate_wordsearch(["KATT", "HUND"], seed=1, size=10)
    assert len(ws.grid) == 10


def test_directions_for_grade():
    assert directions_for_grade(1) == ("E", "S")
    assert set(directions_for_grade(7)) == set(ALL_DIRECTIONS)


@pytest.mark.parametrize(
    "words,kwargs",
    [
        ([], {}),
        (["KATT", "H3ST"], {}),
        (["A" * 16], {}),
        (["KATT"], {"size": 3}),
        (["KATT"], {"directions": ()}),
        (["KATT"], {"directions": ("UP",)}),
    ],
)
def test_invalid_input_rejected(words, kwargs):
    with pytest.raises(ValueError):
        generate_wordsearch(words, **kwargs)
