"""Built-in, original content bank for four math topics.

Every exercise is parametrized and generated from a seeded RNG, and its answer is
computed inline here. ``solvers.py`` holds a separate implementation that the
quality checker uses to re-derive each answer.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Callable

from .models import Exercise
from .solvers import difficulty_score


def fmt_frac(num: int, den: int) -> str:
    """Simplest form, written as an integer or proper/improper fraction ``p/q``."""
    if den < 0:
        num, den = -num, -den
    g = math.gcd(num, den) or 1
    num, den = num // g, den // g
    return str(num) if den == 1 else f"{num}/{den}"


def fmt_num(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.2f}".rstrip("0").rstrip(".")


@dataclass
class TopicSpec:
    key: str
    display: str
    keywords: tuple[str, ...]
    vocabulary: list[str]
    misconceptions: list[str]
    materials: list[str]
    warmup_prompt: str
    model_example: str
    generators: dict[str, Callable[[random.Random, int], Exercise]] = field(default_factory=dict)


def _ex(idx: int, prompt: str, answer: str, kind: str, params: dict, bloom: str,
        word: bool = False) -> Exercise:
    return Exercise(id=f"Q{idx}", prompt=prompt, answer=answer, kind=kind, params=params,
                    bloom_level=bloom, difficulty=difficulty_score(kind, params, word))


# ---------------------------------------------------------------- fractions
def _fr_support(rng: random.Random, i: int) -> Exercise:
    if i % 2 == 0:
        d = rng.choice([4, 5, 6, 8, 10])
        a = rng.randint(1, d - 2)
        b = rng.randint(1, d - a - 1)
        return _ex(i, f"Add the fractions. {a}/{d} + {b}/{d} = ?", fmt_frac(a + b, d),
                   "frac_add_same", {"a": a, "b": b, "d": d}, "Remember")
    k = rng.randint(2, 5)
    n, d = rng.choice([(1, 2), (1, 3), (2, 3), (3, 4), (2, 5)])
    return _ex(i, f"Write {n * k}/{d * k} in its simplest form.", fmt_frac(n, d),
               "frac_simplify", {"n": n * k, "d": d * k}, "Understand")


def _fr_core(rng: random.Random, i: int) -> Exercise:
    b, d = rng.sample([2, 3, 4, 5, 6, 8], 2)
    a, c = rng.randint(1, b - 1), rng.randint(1, d - 1)
    if i % 2 == 0:
        return _ex(i, f"Work out {a}/{b} + {c}/{d}. Give the answer in simplest form.",
                   fmt_frac(a * d + c * b, b * d), "frac_add_unlike",
                   {"a": a, "b": b, "c": c, "d": d}, "Apply")
    if a * d < c * b:
        a, b, c, d = c, d, a, b
    return _ex(i, f"Work out {a}/{b} - {c}/{d}. Give the answer in simplest form.",
               fmt_frac(a * d - c * b, b * d), "frac_sub_unlike",
               {"a": a, "b": b, "c": c, "d": d}, "Apply")


def _fr_extension(rng: random.Random, i: int) -> Exercise:
    mode = i % 3
    if mode == 0:
        b, d = rng.sample([3, 4, 5, 6, 8], 2)
        a, c = 1, 1  # unit fractions with denominators >= 3 always leave a remainder
        return _ex(i, (f"A community garden uses {a}/{b} of its beds for tomatoes and {c}/{d} "
                       f"for beans. What fraction of the beds remains for other crops? "
                       f"Justify each step."),
                   fmt_frac(b * d - a * d - c * b, b * d), "frac_remaining",
                   {"a": a, "b": b, "c": c, "d": d}, "Analyze", word=True)
    if mode == 1:
        b, d = rng.sample([2, 3, 4, 5], 2)
        a, c = rng.randint(1, b), rng.randint(1, d)
        return _ex(i, (f"Calculate {a}/{b} divided by {c}/{d}, then decide whether the result "
                       f"is greater or smaller than {a}/{b} and explain why."),
                   fmt_frac(a * d, b * c), "frac_div", {"a": a, "b": b, "c": c, "d": d},
                   "Evaluate")
    b, d = rng.sample([2, 3, 4, 5, 6], 2)
    a, c = 1, 1
    wrong = f"{a + c}/{b + d}"
    return _ex(i, (f"A classmate claims that {a}/{b} + {c}/{d} = {wrong}. Evaluate the claim, "
                   f"identify the misconception, and determine the correct sum."),
               fmt_frac(a * d + c * b, b * d), "frac_add_unlike",
               {"a": a, "b": b, "c": c, "d": d}, "Evaluate")


# ---------------------------------------------------------------- linear equations
def _lin_support(rng: random.Random, i: int) -> Exercise:
    x = rng.randint(2, 12)
    if i % 2 == 0:
        a = rng.randint(1, 9)
        return _ex(i, f"Solve. x + {a} = {x + a}", f"x = {x}", "lin_add",
                   {"a": a, "b": x + a}, "Remember")
    a = rng.randint(2, 6)
    return _ex(i, f"Solve. {a}x = {a * x}", f"x = {x}", "lin_mul", {"a": a, "b": a * x},
               "Understand")


def _lin_core(rng: random.Random, i: int) -> Exercise:
    x = rng.randint(-6, 12)
    a = rng.randint(2, 9)
    b = rng.choice([v for v in range(-15, 16) if v != 0])
    c = a * x + b
    sign = "+" if b > 0 else "-"
    return _ex(i, f"Solve for x: {a}x {sign} {abs(b)} = {c}. Check your answer.", f"x = {x}",
               "lin_two_step", {"a": a, "b": b, "c": c}, "Apply")


def _lin_extension(rng: random.Random, i: int) -> Exercise:
    if i % 2 == 0:
        x = rng.randint(-5, 9)
        a, c = rng.sample(range(2, 10), 2)
        b = rng.randint(-10, 10)
        d = a * x + b - c * x
        return _ex(i, (f"Solve {a}x + {b} = {c}x + {d}, then explain which step removes the "
                       f"variable from one side.").replace("+ -", "- "),
                   f"x = {x}", "lin_both_sides", {"a": a, "b": b, "c": c, "d": d}, "Analyze")
    fee = rng.choice([5, 8, 10, 12, 15])
    rate = rng.choice([3, 4, 6, 7, 9])
    x = rng.randint(3, 14)
    total = fee + rate * x
    return _ex(i, (f"A bicycle rental charges a {fee} dollar booking fee plus {rate} dollars per "
                   f"hour. A family paid {total} dollars. Write an equation, solve it, and "
                   f"interpret the solution in context."),
               f"x = {x} hours", "lin_word", {"fee": fee, "rate": rate, "total": total},
               "Analyze", word=True)


# ---------------------------------------------------------------- area & perimeter
def _ap_support(rng: random.Random, i: int) -> Exercise:
    l, w = rng.randint(3, 10), rng.randint(2, 8)
    if i % 2 == 0:
        return _ex(i, f"A rectangle is {l} cm long and {w} cm wide. Find the perimeter.",
                   f"{2 * (l + w)} cm", "rect_perimeter", {"l": l, "w": w}, "Remember")
    return _ex(i, f"A rectangle is {l} cm long and {w} cm wide. Find the area.",
               f"{l * w} cm²", "rect_area", {"l": l, "w": w}, "Understand")


def _ap_core(rng: random.Random, i: int) -> Exercise:
    if i % 2 == 0:
        b, h = rng.randint(4, 16), rng.randint(3, 12)
        return _ex(i, f"Find the area of a triangle with base {b} m and height {h} m.",
                   f"{fmt_num(b * h / 2)} m²", "tri_area", {"b": b, "h": h}, "Apply")
    w, l = rng.randint(3, 9), rng.randint(4, 15)
    return _ex(i, (f"A rectangle has an area of {l * w} m² and a width of {w} m. "
                   f"Find its length."), f"{l} m", "rect_missing_side",
               {"area": l * w, "w": w}, "Apply")


def _ap_extension(rng: random.Random, i: int) -> Exercise:
    L, W = rng.randint(10, 20), rng.randint(8, 14)
    l2, w2 = rng.randint(2, L // 2), rng.randint(2, W // 2)
    params = {"L": L, "W": W, "l2": l2, "w2": w2}
    if i % 2 == 0:
        return _ex(i, (f"An L-shaped patio is made by removing a {l2} m by {w2} m corner from a "
                       f"{L} m by {W} m rectangle. Calculate the area of the patio and describe "
                       f"your strategy."), f"{L * W - l2 * w2} m²", "l_shape_area", params,
                   "Analyze", word=True)
    return _ex(i, (f"The same kind of L-shape: a {l2} m by {w2} m corner is removed from a {L} m "
                   f"by {W} m rectangle. Determine the perimeter and explain why it equals or "
                   f"differs from the original rectangle's perimeter."),
               f"{2 * L + 2 * W} m", "l_shape_perimeter", params, "Evaluate", word=True)


# ---------------------------------------------------------------- percentages
def _pc_support(rng: random.Random, i: int) -> Exercise:
    p = rng.choice([10, 25, 50])
    n = rng.choice([20, 40, 60, 80, 100, 120, 200])
    return _ex(i, f"Find {p}% of {n}.", fmt_num(p * n / 100), "pct_easy", {"p": p, "n": n},
               "Remember" if p != 25 else "Understand")


def _pc_core(rng: random.Random, i: int) -> Exercise:
    if i % 2 == 0:
        p = rng.choice([5, 15, 20, 30, 35, 40, 60, 75])
        n = rng.choice([40, 60, 80, 120, 160, 240, 300])
        return _ex(i, f"Calculate {p}% of {n}.", fmt_num(p * n / 100), "pct_of",
                   {"p": p, "n": n}, "Apply")
    price = rng.choice([20, 36, 48, 50, 64, 80, 120])
    p = rng.choice([10, 15, 20, 25, 30])
    direction = rng.choice([-1, 1])
    word = "decreases" if direction < 0 else "increases"
    new = price * (100 + direction * p) / 100
    return _ex(i, f"A price of ${price} {word} by {p}%. What is the new price?",
               f"${new:.2f}", "pct_change_price",
               {"price": price, "p": p, "direction": direction}, "Apply")


def _pc_extension(rng: random.Random, i: int) -> Exercise:
    if i % 2 == 0:
        p = rng.choice([10, 20, 25, 50])
        original = rng.choice([40, 60, 80, 120, 160, 200])
        final = original * (100 + p) // 100  # all choices divide exactly
        return _ex(i, (f"After a {p}% increase, a membership costs ${final}. Determine the "
                       f"original cost and explain why subtracting {p}% of ${final} gives the "
                       f"wrong answer."), f"${original}", "pct_reverse",
                   {"p": p, "final": final}, "Evaluate", word=True)
    k = rng.choice([-30, -20, -10, 15, 20, 40, 60])
    # only keep starting values where the change is a whole number of students
    old = rng.choice([v for v in (40, 50, 80, 120, 200, 250) if v * k % 100 == 0])
    new = old * (100 + k) // 100
    return _ex(i, (f"Attendance at a science club changed from {old} to {new} students. "
                   f"Calculate the percentage change and analyze whether it represents growth "
                   f"or decline."), f"{fmt_num(k)}%", "pct_change_between",
               {"old": old, "new": new}, "Analyze", word=True)


TOPICS: dict[str, TopicSpec] = {
    "fractions": TopicSpec(
        key="fractions", display="Adding and Subtracting Fractions",
        keywords=("fraction", "numerator", "denominator"),
        vocabulary=["numerator", "denominator", "equivalent fraction", "common denominator",
                    "simplest form"],
        misconceptions=["Adding numerators and denominators separately (1/2 + 1/3 = 2/5).",
                        "Believing a larger denominator always means a larger fraction."],
        materials=["Fraction strips", "Mini whiteboards", "Number line poster"],
        warmup_prompt="Shade 1/2, 2/4 and 4/8 of three identical bars. What do you notice?",
        model_example="1/3 + 1/4 = 4/12 + 3/12 = 7/12",
        generators={"support": _fr_support, "core": _fr_core, "extension": _fr_extension},
    ),
    "linear_equations": TopicSpec(
        key="linear_equations", display="Solving Linear Equations",
        keywords=("linear", "equation", "solve for x", "algebra"),
        vocabulary=["variable", "coefficient", "constant", "inverse operation", "solution"],
        misconceptions=["Applying an operation to only one side of the equation.",
                        "Sign errors when moving a negative constant."],
        materials=["Balance-scale diagram", "Algebra tiles", "Mini whiteboards"],
        warmup_prompt="I think of a number, multiply it by 3 and add 4. I get 19. What is it?",
        model_example="3x + 4 = 19  ->  3x = 15  ->  x = 5",
        generators={"support": _lin_support, "core": _lin_core, "extension": _lin_extension},
    ),
    "area_perimeter": TopicSpec(
        key="area_perimeter", display="Area and Perimeter",
        keywords=("area", "perimeter", "rectangle", "triangle"),
        vocabulary=["area", "perimeter", "square unit", "base", "height", "composite shape"],
        misconceptions=["Confusing area with perimeter.",
                        "Forgetting to halve base x height for a triangle."],
        materials=["Grid paper", "Rulers", "Square tiles"],
        warmup_prompt="Draw two different rectangles on grid paper that both have an area of 12 squares.",
        model_example="Rectangle 6 cm x 4 cm: P = 2(6 + 4) = 20 cm, A = 6 x 4 = 24 cm²",
        generators={"support": _ap_support, "core": _ap_core, "extension": _ap_extension},
    ),
    "percentages": TopicSpec(
        key="percentages", display="Percentages in Context",
        keywords=("percent", "percentage", "%", "discount"),
        vocabulary=["percent", "per hundred", "increase", "decrease", "original value"],
        misconceptions=["Reversing a percentage increase by subtracting the same percentage.",
                        "Treating 'percent of' as division by the percentage."],
        materials=["Hundred-square grids", "Calculators (extension group only)", "Price cards"],
        warmup_prompt="Shade 10%, 25% and 50% of three hundred-square grids.",
        model_example="15% of 80 = 10% of 80 + 5% of 80 = 8 + 4 = 12",
        generators={"support": _pc_support, "core": _pc_core, "extension": _pc_extension},
    ),
}


class UnsupportedTopic(ValueError):
    pass


def resolve_topic(topic: str) -> TopicSpec:
    t = topic.lower()
    for spec in TOPICS.values():
        if spec.key.replace("_", " ") in t or any(k in t for k in spec.keywords):
            return spec
    raise UnsupportedTopic(
        f"Topic '{topic}' is not in the offline content bank "
        f"({', '.join(TOPICS)}). Use the Claude backend for other topics.")


def generate_items(spec: TopicSpec, level: str, n: int, rng: random.Random,
                   start: int = 1) -> list[Exercise]:
    gen = spec.generators[level]
    items: list[Exercise] = []
    seen: set[str] = set()
    i = start
    attempts = 0
    while len(items) < n and attempts < n * 20:
        attempts += 1
        ex = gen(rng, i)
        if ex.prompt in seen:
            continue
        seen.add(ex.prompt)
        ex.id = f"Q{len(items) + 1}"
        items.append(ex)
        i += 1
    return items
