"""Deterministic offline template engine: builds the lesson plan and three worksheets."""
from __future__ import annotations

import random

from .content_bank import TopicSpec, generate_items, resolve_topic
from .models import (LessonPackage, LessonPlan, LessonRequest, Objective, Phase,
                     PHASE_ORDER, Worksheet)

PHASE_WEIGHTS = {
    "Warm-up": 0.12,
    "Direct instruction": 0.22,
    "Guided practice": 0.22,
    "Independent practice": 0.30,
    "Exit ticket": 0.14,
}
MIN_PHASE_MINUTES = 4

BLOOM_VERBS = {
    "Remember": ["recall", "identify", "state"],
    "Understand": ["explain", "describe", "represent"],
    "Apply": ["calculate", "solve", "use"],
    "Analyze": ["compare", "analyze", "break down"],
    "Evaluate": ["justify", "evaluate", "critique"],
    "Create": ["design", "construct", "compose"],
}


def allocate_minutes(duration: int, weights: dict[str, float] = PHASE_WEIGHTS,
                     minimum: int = MIN_PHASE_MINUTES) -> dict[str, int]:
    """Largest-remainder allocation so the phases sum exactly to ``duration``."""
    names = list(weights)
    if duration < minimum * len(names):
        raise ValueError("duration too short for all lesson phases")
    total_w = sum(weights.values())
    spare = duration - minimum * len(names)
    raw = {n: spare * weights[n] / total_w for n in names}
    alloc = {n: minimum + int(raw[n]) for n in names}
    leftover = duration - sum(alloc.values())
    order = sorted(names, key=lambda n: (raw[n] - int(raw[n]), weights[n]), reverse=True)
    for n in order[:leftover]:
        alloc[n] += 1
    return alloc


def build_objectives(req: LessonRequest, spec: TopicSpec) -> list[Objective]:
    topic = spec.display.lower()
    v = BLOOM_VERBS
    return [
        Objective(bloom_level="Understand", verb=v["Understand"][0], target_group="support",
                  text=f"Learners will {v['Understand'][0]} the key vocabulary of {topic} "
                       f"({', '.join(spec.vocabulary[:3])}) using a visual model."),
        Objective(bloom_level="Apply", verb=v["Apply"][0], target_group="all",
                  text=f"Learners will {v['Apply'][0]} {topic} problems accurately: "
                       f"{req.learning_objective.rstrip('.')}."),
        Objective(bloom_level="Analyze", verb=v["Analyze"][1], target_group="core",
                  text=f"Learners will {v['Analyze'][1]} worked solutions to locate the step "
                       f"where a common error occurs."),
        Objective(bloom_level="Evaluate", verb=v["Evaluate"][0], target_group="extension",
                  text=f"Learners will {v['Evaluate'][0]} their method in a written sentence and "
                       f"critique a peer's claim about {topic}."),
    ]


def build_phases(req: LessonRequest, spec: TopicSpec, minutes: dict[str, int]) -> list[Phase]:
    cp = req.class_profile
    return [
        Phase(name="Warm-up", minutes=minutes["Warm-up"],
              teacher_actions=[f"Display the starter: {spec.warmup_prompt}",
                               "Cold-call three learners to share what they notice."],
              student_actions=["Work on mini whiteboards individually, then compare with a partner."],
              differentiation="Support group receives a partially completed model."),
        Phase(name="Direct instruction", minutes=minutes["Direct instruction"],
              teacher_actions=[f"Model the method step by step: {spec.model_example}",
                               f"Introduce vocabulary: {', '.join(spec.vocabulary)}.",
                               f"Name the misconception: {spec.misconceptions[0]}"],
              student_actions=["Copy the worked example and annotate each step."],
              differentiation="Pause after each step for a thumbs check; re-model for the support group."),
        Phase(name="Guided practice", minutes=minutes["Guided practice"],
              teacher_actions=["Solve two problems together using 'I do, we do, you do'.",
                               f"Circulate to the {cp.support} learners in the support group first."],
              student_actions=["Attempt each problem, then check with a partner before the reveal."],
              differentiation="Extension learners explain the method to the class instead of copying."),
        Phase(name="Independent practice", minutes=minutes["Independent practice"],
              teacher_actions=["Hand out the three worksheets by readiness level.",
                               "Run a 2-minute mid-point check on the first two items."],
              student_actions=[f"Support ({cp.support}): scaffolded sheet. Core ({cp.core}): "
                               f"grade-level sheet. Extension ({cp.extension}): reasoning sheet."],
              differentiation="Learners may move up a level after three correct answers in a row."),
        Phase(name="Exit ticket", minutes=minutes["Exit ticket"],
              teacher_actions=["Collect the exit ticket and sort into 'secure / nearly / not yet'."],
              student_actions=["Answer three questions independently without notes."],
              differentiation="Read questions aloud for learners who need it."),
    ]


WORKSHEET_COPY = {
    "support": {
        "title": "Support",
        "instructions": "Read each question. Use the model to help you. Write your answer in the box. Show one step.",
        "hint": "Look at the example first. Do one step at a time.",
    },
    "core": {
        "title": "Core",
        "instructions": ("Answer every question and show your working clearly. Check each "
                         "answer by substituting or estimating before moving on."),
        "hint": "Give exact answers in simplest form and include units where needed.",
    },
    "extension": {
        "title": "Extension",
        "instructions": ("Solve each problem, then justify your reasoning in complete sentences. "
                         "Where a claim is presented, evaluate its validity and identify the "
                         "underlying misconception before providing a corrected solution."),
        "hint": "Consider whether an alternative strategy would be more efficient.",
    },
}


def build_worksheets(req: LessonRequest, spec: TopicSpec, rng: random.Random) -> list[Worksheet]:
    sheets = []
    for level in ("support", "core", "extension"):
        copy = WORKSHEET_COPY[level]
        items = generate_items(spec, level, req.items_per_worksheet, rng)
        sheets.append(Worksheet(level=level, title=spec.display,
                                instructions=copy["instructions"], hint=copy["hint"],
                                exercises=items))
    return sheets


def build_offline_package(req: LessonRequest) -> LessonPackage:
    spec = resolve_topic(req.topic)
    rng = random.Random(f"{req.seed}-{spec.key}-{req.grade}")
    minutes = allocate_minutes(req.duration_minutes)
    exit_ticket = generate_items(spec, "core", 3, random.Random(f"exit-{req.seed}-{spec.key}"))
    for ex in exit_ticket:
        ex.id = ex.id.replace("Q", "E")
    cp = req.class_profile
    plan = LessonPlan(
        title=f"{spec.display} (Grade {req.grade})",
        subject=req.subject, grade=req.grade, topic=spec.display,
        duration_minutes=req.duration_minutes,
        objectives=build_objectives(req, spec),
        materials=spec.materials + ["Differentiated worksheets (support / core / extension)"],
        phases=build_phases(req, spec, minutes),
        grouping_notes=(f"{cp.total} learners: {cp.support} support, {cp.core} core, "
                        f"{cp.extension} extension. Seat the support group near the board; "
                        f"pair one extension learner with each core table during guided practice."),
        exit_ticket=exit_ticket,
    )
    assert [p.name for p in plan.phases] == PHASE_ORDER
    return LessonPackage(request=req, plan=plan, worksheets=build_worksheets(req, spec, rng),
                         backend="offline-template", meta={"topic_key": spec.key})
