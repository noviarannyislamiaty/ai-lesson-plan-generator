from fractions import Fraction

import pytest

from lessonforge.generator import generate_and_check, generate_package
from lessonforge.quality import check_package
from lessonforge.readability import count_syllables, fk_grade
from lessonforge.solvers import answers_match, parse_answer, solve

from conftest import SAMPLES, load_sample


@pytest.mark.parametrize("text,value", [
    ("3/4", Fraction(3, 4)), ("x = -3", Fraction(-3)), ("24 cm²", Fraction(24)),
    ("$18.50", Fraction("18.5")), ("1 1/2", Fraction(3, 2)), ("-20%", Fraction(-20)),
    ("x = 7 hours", Fraction(7))])
def test_parse_answer(text, value):
    assert parse_answer(text) == value


def test_parse_answer_without_number():
    with pytest.raises(ValueError):
        parse_answer("no idea")


@pytest.mark.parametrize("kind,params,expected", [
    ("frac_add_unlike", {"a": 1, "b": 3, "c": 1, "d": 4}, Fraction(7, 12)),
    ("frac_div", {"a": 3, "b": 4, "c": 1, "d": 2}, Fraction(3, 2)),
    ("lin_both_sides", {"a": 5, "b": 2, "c": 3, "d": 10}, Fraction(4)),
    ("l_shape_perimeter", {"L": 12, "W": 8, "l2": 3, "w2": 2}, Fraction(40)),
    ("pct_reverse", {"p": 25, "final": 150}, Fraction(120)),
    ("pct_change_between", {"old": 80, "new": 64}, Fraction(-20)),
])
def test_solvers_known_values(kind, params, expected):
    assert solve(kind, params) == expected


def test_answers_match_tolerance():
    assert answers_match(Fraction(1, 3), "0.333")
    assert not answers_match(Fraction(1, 3), "0.3")


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_samples_pass_all_quality_checks(path):
    _, report = generate_and_check(load_sample(path))
    assert report.passed, [c for c in report.checks if not c.passed]
    assert report.items_unverifiable == 0


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_answer_keys_hold_across_many_seeds(path):
    req = load_sample(path)
    for seed in range(40):
        rep = check_package(generate_package(req.model_copy(update={"seed": seed})))
        assert rep.answer_errors == [], (seed, rep.answer_errors)


def test_checker_detects_corrupted_answer(base_request):
    pkg = generate_package(base_request)
    pkg.worksheets[1].exercises[0].answer = "999/1000"
    rep = check_package(pkg)
    assert not rep.passed
    assert rep.answer_errors[0]["sheet"] == "core"


def test_checker_detects_timing_error(base_request):
    pkg = generate_package(base_request)
    pkg.plan.phases[0].minutes += 5
    rep = check_package(pkg)
    failed = {c.name for c in rep.checks if not c.passed}
    assert "timing_sums_to_duration" in failed


def test_checker_detects_missing_higher_order(base_request):
    pkg = generate_package(base_request)
    for o in pkg.plan.objectives:
        o.bloom_level = "Remember"
    rep = check_package(pkg)
    assert "bloom_higher_order_objective" in {c.name for c in rep.checks if not c.passed}


def test_readability_gradient(base_request):
    rep = check_package(generate_package(base_request))
    assert rep.readability["support"] < rep.readability["core"] < rep.readability["extension"]


def test_fk_grade_orders_simple_vs_complex_text():
    simple = "Add the two numbers. Write the sum. Show one step."
    hard = ("Evaluate the mathematical justification provided, identifying the underlying "
            "misconception and constructing an alternative representation.")
    assert fk_grade(simple) < fk_grade(hard)


def test_syllable_counter():
    assert count_syllables("cat") == 1
    assert count_syllables("fraction") == 2
    assert count_syllables("denominator") >= 4
