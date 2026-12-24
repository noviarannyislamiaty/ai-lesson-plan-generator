"""Independent answer recomputation used by the quality checker.

The content bank computes answers inline while it builds exercises. This module
re-derives every answer from the exercise's ``kind`` + ``params`` with a separate
implementation, so the checker is not just re-reading the generator's own output.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Any, Callable

Number = Fraction


def _f(x: Any) -> Fraction:
    return Fraction(str(x))


def _frac_add_same(p):  # a/d + b/d
    return Fraction(p["a"] + p["b"], p["d"])


def _frac_simplify(p):
    return Fraction(p["n"], p["d"])


def _frac_add_unlike(p):
    return Fraction(p["a"] * p["d"] + p["c"] * p["b"], p["b"] * p["d"])


def _frac_sub_unlike(p):
    return Fraction(p["a"] * p["d"] - p["c"] * p["b"], p["b"] * p["d"])


def _frac_mul(p):
    return Fraction(p["a"] * p["c"], p["b"] * p["d"])


def _frac_div(p):
    return Fraction(p["a"] * p["d"], p["b"] * p["c"])


def _frac_remaining(p):
    return 1 - Fraction(p["a"], p["b"]) - Fraction(p["c"], p["d"])


def _lin_add(p):
    return _f(p["b"]) - _f(p["a"])


def _lin_mul(p):
    return _f(p["b"]) / _f(p["a"])


def _lin_two_step(p):
    return (_f(p["c"]) - _f(p["b"])) / _f(p["a"])


def _lin_both_sides(p):
    return (_f(p["d"]) - _f(p["b"])) / (_f(p["a"]) - _f(p["c"]))


def _lin_word(p):
    return (_f(p["total"]) - _f(p["fee"])) / _f(p["rate"])


def _rect_perimeter(p):
    return 2 * (_f(p["l"]) + _f(p["w"]))


def _rect_area(p):
    return _f(p["l"]) * _f(p["w"])


def _tri_area(p):
    return _f(p["b"]) * _f(p["h"]) / 2


def _rect_missing_side(p):
    return _f(p["area"]) / _f(p["w"])


def _l_shape_area(p):
    return _f(p["L"]) * _f(p["W"]) - _f(p["l2"]) * _f(p["w2"])


def _l_shape_perimeter(p):
    # Cutting a rectangle out of one corner leaves the outer perimeter unchanged.
    return 2 * (_f(p["L"]) + _f(p["W"]))


def _pct_of(p):
    return _f(p["p"]) * _f(p["n"]) / 100


def _pct_change_price(p):
    return _f(p["price"]) * (100 + int(p["direction"]) * _f(p["p"])) / 100


def _pct_reverse(p):
    return _f(p["final"]) * 100 / (100 + _f(p["p"]))


def _pct_change_between(p):
    return (_f(p["new"]) - _f(p["old"])) * 100 / _f(p["old"])


SOLVERS: dict[str, Callable[[dict], Fraction]] = {
    "frac_add_same": _frac_add_same,
    "frac_simplify": _frac_simplify,
    "frac_add_unlike": _frac_add_unlike,
    "frac_sub_unlike": _frac_sub_unlike,
    "frac_mul": _frac_mul,
    "frac_div": _frac_div,
    "frac_remaining": _frac_remaining,
    "lin_add": _lin_add,
    "lin_mul": _lin_mul,
    "lin_two_step": _lin_two_step,
    "lin_both_sides": _lin_both_sides,
    "lin_word": _lin_word,
    "rect_perimeter": _rect_perimeter,
    "rect_area": _rect_area,
    "tri_area": _tri_area,
    "rect_missing_side": _rect_missing_side,
    "l_shape_area": _l_shape_area,
    "l_shape_perimeter": _l_shape_perimeter,
    "pct_easy": _pct_of,
    "pct_of": _pct_of,
    "pct_change_price": _pct_change_price,
    "pct_reverse": _pct_reverse,
    "pct_change_between": _pct_change_between,
}

# Number of distinct operations a learner must carry out.
STEPS: dict[str, int] = {
    "frac_add_same": 1, "frac_simplify": 1, "frac_add_unlike": 3, "frac_sub_unlike": 3,
    "frac_mul": 2, "frac_div": 3, "frac_remaining": 4,
    "lin_add": 1, "lin_mul": 1, "lin_two_step": 2, "lin_both_sides": 3, "lin_word": 3,
    "rect_perimeter": 1, "rect_area": 1, "tri_area": 2, "rect_missing_side": 2,
    "l_shape_area": 3, "l_shape_perimeter": 3,
    "pct_easy": 1, "pct_of": 2, "pct_change_price": 3, "pct_reverse": 3, "pct_change_between": 3,
}


def solve(kind: str, params: dict) -> Fraction:
    if kind not in SOLVERS:
        raise KeyError(f"no solver for kind '{kind}'")
    return SOLVERS[kind](params)


def difficulty_score(kind: str, params: dict, word_problem: bool = False) -> float:
    """Transparent heuristic: steps + number size + word-problem load (0..~7)."""
    nums = [abs(float(v)) for v in params.values() if isinstance(v, (int, float))]
    magnitude = math.log10(max(nums) + 1) if nums else 0.0
    return round(STEPS.get(kind, 2) + 0.6 * magnitude + (1.0 if word_problem else 0.0), 2)


_FRAC_RE = re.compile(r"(-?\d+)\s+(\d+)/(\d+)|(-?\d+)/(\d+)|(-?\d+(?:\.\d+)?)")


def parse_answer(text: str) -> Fraction:
    """Extract the first numeric value from an answer string.

    Handles ``3/4``, ``1 1/2`` (mixed number), ``x = -3``, ``24 cm²``, ``$18.50``, ``12.5%``.
    """
    cleaned = text.replace(",", "").replace("$", "")
    m = _FRAC_RE.search(cleaned)
    if not m:
        raise ValueError(f"no number in answer: {text!r}")
    if m.group(1) is not None:
        whole, num, den = int(m.group(1)), int(m.group(2)), int(m.group(3))
        sign = -1 if whole < 0 else 1
        return Fraction(whole) + sign * Fraction(num, den)
    if m.group(4) is not None:
        return Fraction(int(m.group(4)), int(m.group(5)))
    return Fraction(m.group(6))


def answers_match(expected: Fraction, given_text: str, tol: float = 0.005) -> bool:
    try:
        given = parse_answer(given_text)
    except ValueError:
        return False
    return abs(float(given) - float(expected)) <= tol
