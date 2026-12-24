"""Quality checker: timing, Bloom coverage, answer-key correctness, readability by level."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from statistics import mean

from .models import BLOOM_ORDER, LEVELS, PHASE_ORDER, LessonPackage
from .readability import fk_grade
from .solvers import SOLVERS, answers_match, solve

HIGHER_ORDER = {"Analyze", "Evaluate", "Create"}


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class QualityReport:
    checks: list[Check] = field(default_factory=list)
    answer_errors: list[dict] = field(default_factory=list)
    readability: dict[str, float] = field(default_factory=dict)
    difficulty: dict[str, float] = field(default_factory=dict)
    items_verified: int = 0
    items_unverifiable: int = 0

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def score(self) -> float:
        return round(sum(c.passed for c in self.checks) / max(1, len(self.checks)), 3)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["passed"] = self.passed
        d["score"] = self.score
        return d


def worksheet_text(ws) -> str:
    parts = [ws.instructions, ws.hint] + [e.prompt for e in ws.exercises]
    return " ".join(p if p.rstrip().endswith((".", "?", "!")) else p + "." for p in parts if p)


def check_package(pkg: LessonPackage, readability_slack: float = 1.0) -> QualityReport:
    rep = QualityReport()
    plan = pkg.plan

    # 1. timing
    total = sum(p.minutes for p in plan.phases)
    rep.checks.append(Check("timing_sums_to_duration", total == plan.duration_minutes,
                            f"phases sum to {total} min, lesson is {plan.duration_minutes} min"))
    names = [p.name for p in plan.phases]
    rep.checks.append(Check("phase_sequence", names == PHASE_ORDER,
                            "expected " + " > ".join(PHASE_ORDER)))
    rep.checks.append(Check("no_empty_phase", all(p.minutes >= 3 for p in plan.phases),
                            "every phase gets at least 3 minutes"))

    # 2. Bloom coverage
    levels = {o.bloom_level for o in plan.objectives}
    for ws in pkg.worksheets:
        levels |= {e.bloom_level for e in ws.exercises}
    rep.checks.append(Check("bloom_breadth", len(levels) >= 4,
                            f"{len(levels)} distinct Bloom levels: "
                            f"{sorted(levels, key=BLOOM_ORDER.index)}"))
    rep.checks.append(Check("bloom_higher_order_objective",
                            any(o.bloom_level in HIGHER_ORDER for o in plan.objectives),
                            "at least one objective at Analyze or above"))
    ext_hot = [e for e in pkg.worksheet("extension").exercises if e.bloom_level in HIGHER_ORDER]
    rep.checks.append(Check("extension_is_higher_order",
                            len(ext_hot) >= 0.5 * len(pkg.worksheet("extension").exercises),
                            f"{len(ext_hot)} extension items at Analyze or above"))

    # 3. answer keys (recomputed independently)
    all_items = [("exit", e) for e in plan.exit_ticket]
    all_items += [(ws.level, e) for ws in pkg.worksheets for e in ws.exercises]
    for where, ex in all_items:
        if ex.kind not in SOLVERS:
            rep.items_unverifiable += 1
            continue
        expected = solve(ex.kind, ex.params)
        rep.items_verified += 1
        if not answers_match(expected, ex.answer):
            rep.answer_errors.append({"sheet": where, "id": ex.id, "given": ex.answer,
                                      "expected": str(expected)})
    rep.checks.append(Check("answer_keys_correct", not rep.answer_errors,
                            f"{rep.items_verified - len(rep.answer_errors)}/{rep.items_verified} "
                            f"recomputed answers match; {rep.items_unverifiable} not machine-checkable"))

    # 4. readability + difficulty gradient
    for ws in pkg.worksheets:
        rep.readability[ws.level] = fk_grade(worksheet_text(ws))
        rep.difficulty[ws.level] = round(mean(e.difficulty for e in ws.exercises), 2)
    grade = plan.grade
    rep.checks.append(Check("support_readable_for_grade",
                            rep.readability["support"] <= grade + readability_slack,
                            f"support FK grade {rep.readability['support']} vs learner grade {grade}"))
    rep.checks.append(Check("readability_gradient",
                            rep.readability["support"] < rep.readability["extension"],
                            f"FK grades by level: {rep.readability}"))
    d = rep.difficulty
    rep.checks.append(Check("difficulty_gradient",
                            d["support"] < d["core"] < d["extension"],
                            f"mean difficulty by level: {d}"))
    rep.checks.append(Check("three_levels_present",
                            sorted(ws.level for ws in pkg.worksheets) == sorted(LEVELS),
                            "support, core and extension worksheets present"))
    return rep
