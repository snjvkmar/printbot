"""Deterministic word-search generator. Placement and solution are computed here, never by an LLM."""
from __future__ import annotations

import math
import random
from collections.abc import Sequence

from app.core.schemas import Direction, WordPlacement, WordSearch

DELTAS: dict[str, tuple[int, int]] = {
    "E": (0, 1),
    "W": (0, -1),
    "S": (1, 0),
    "N": (-1, 0),
    "SE": (1, 1),
    "SW": (1, -1),
    "NE": (-1, 1),
    "NW": (-1, -1),
}
ALL_DIRECTIONS: tuple[Direction, ...] = ("E", "W", "S", "N", "SE", "SW", "NE", "NW")
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ"
EMPTY = ""
MIN_SIZE = 8
MAX_SIZE = 15


def directions_for_grade(grade: int) -> tuple[Direction, ...]:
    """Younger children get left-to-right and top-to-bottom only."""
    if grade <= 2:
        return ("E", "S")
    if grade == 3:
        return ("E", "S", "SE")
    if grade <= 5:
        return ("E", "W", "S", "N", "SE")
    return ALL_DIRECTIONS


def normalize_word(word: str) -> str:
    cleaned = "".join(word.split()).upper()
    if not cleaned or not cleaned.isalpha():
        raise ValueError(f"word must contain letters only: {word!r}")
    return cleaned


def word_at(grid: list[list[str]], placement: WordPlacement) -> str:
    """Read the letters a placement covers; raises IndexError if it leaves the grid."""
    dr, dc = DELTAS[placement.direction]
    letters = []
    for i in range(len(placement.word)):
        r, c = placement.row + dr * i, placement.col + dc * i
        if r < 0 or c < 0:
            raise IndexError("placement leaves the grid")
        letters.append(grid[r][c])
    return "".join(letters)


def count_occurrences(grid: list[list[str]], word: str) -> int:
    """Count start positions x directions (all 8) where `word` reads out in the grid."""
    rows, cols = len(grid), len(grid[0])
    total = 0
    for r in range(rows):
        for c in range(cols):
            for dr, dc in DELTAS.values():
                end_r, end_c = r + dr * (len(word) - 1), c + dc * (len(word) - 1)
                if not (0 <= end_r < rows and 0 <= end_c < cols):
                    continue
                if all(grid[r + dr * i][c + dc * i] == word[i] for i in range(len(word))):
                    total += 1
    return total


def _default_size(words: list[str]) -> int:
    letters = sum(len(w) for w in words)
    size = max(len(max(words, key=len)), MIN_SIZE, math.ceil(math.sqrt(letters * 2.5)))
    return min(size, MAX_SIZE)


def _try_place(
    rng: random.Random, words: list[str], size: int, directions: Sequence[str]
) -> tuple[list[list[str]], list[WordPlacement]] | None:
    grid = [[EMPTY] * size for _ in range(size)]
    placements: list[WordPlacement] = []
    for word in sorted(words, key=len, reverse=True):
        placed = False
        for _ in range(300):
            direction = rng.choice(list(directions))
            dr, dc = DELTAS[direction]
            row, col = rng.randrange(size), rng.randrange(size)
            end_r, end_c = row + dr * (len(word) - 1), col + dc * (len(word) - 1)
            if not (0 <= end_r < size and 0 <= end_c < size):
                continue
            cells = [(row + dr * i, col + dc * i) for i in range(len(word))]
            if all(grid[r][c] in (EMPTY, word[i]) for i, (r, c) in enumerate(cells)):
                for i, (r, c) in enumerate(cells):
                    grid[r][c] = word[i]
                placements.append(WordPlacement(word=word, row=row, col=col, direction=direction))
                placed = True
                break
        if not placed:
            return None
    return grid, placements


def _fill(
    rng: random.Random, grid: list[list[str]], words: list[str], baseline: dict[str, int]
) -> list[list[str]] | None:
    """Fill empty cells with random letters, without creating extra copies of any word."""
    for _ in range(50):
        filled = [[cell or rng.choice(ALPHABET) for cell in row] for row in grid]
        if all(count_occurrences(filled, w) == baseline[w] for w in words):
            return filled
    return None


def generate_wordsearch(
    words: Sequence[str],
    *,
    title: str = "Ordjakt",
    seed: int = 0,
    size: int | None = None,
    directions: Sequence[Direction] = ("E", "S"),
) -> WordSearch:
    """Build a word search; same arguments always give the same puzzle."""
    normalized = list(dict.fromkeys(normalize_word(w) for w in words))
    if not normalized:
        raise ValueError("at least one word is required")
    longest = max(len(w) for w in normalized)
    if longest > MAX_SIZE:
        raise ValueError(f"word too long for a {MAX_SIZE}x{MAX_SIZE} grid: {longest} letters")
    if not directions or any(d not in DELTAS for d in directions):
        raise ValueError("directions must be a non-empty subset of the 8 compass directions")
    if size is not None and not longest <= size <= MAX_SIZE:
        raise ValueError(f"size must be between {longest} and {MAX_SIZE}")

    rng = random.Random(f"{seed}:{','.join(normalized)}:{','.join(directions)}")
    start = size if size is not None else _default_size(normalized)
    sizes = [start] if size is not None else list(range(start, MAX_SIZE + 1))

    for current in sizes:
        for _ in range(20):
            placed = _try_place(rng, normalized, current, directions)
            if placed is None:
                continue
            grid, placements = placed
            baseline = {w: count_occurrences(grid, w) for w in normalized}
            filled = _fill(rng, grid, normalized, baseline)
            if filled is not None:
                by_word = {p.word: p for p in placements}
                return WordSearch(
                    title=title,
                    words=normalized,
                    grid=filled,
                    solution=[by_word[w] for w in normalized],
                )
    raise ValueError("could not fit all words; use fewer or shorter words")
