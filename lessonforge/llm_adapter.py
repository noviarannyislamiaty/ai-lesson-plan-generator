"""Claude adapter: JSON-schema structured output, validated with pydantic.

NOTE: this adapter was NOT called against the live API while building the portfolio
(no API key was available). It is exercised in tests with a fake client that returns
canned JSON, which covers prompt building, schema export, parsing, validation and
conversion. The offline template engine is the default backend.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from .models import (BloomLevel, Exercise, LessonPackage, LessonPlan, LessonRequest, Objective,
                     Phase, PhaseName, Worksheet)
from .solvers import SOLVERS, difficulty_score

DEFAULT_MODEL = "claude-opus-5-5"


class LLMExercise(BaseModel):
    prompt: str
    answer: str
    bloom_level: BloomLevel
    kind: str = Field(description="One of the known solver kinds, or 'free'")
    params_json: str = Field(description="JSON object of numeric parameters for the kind, or '{}'")


class LLMWorksheet(BaseModel):
    level: Literal["support", "core", "extension"]
    title: str
    instructions: str
    hint: str
    exercises: list[LLMExercise]


class LLMPhase(BaseModel):
    name: PhaseName
    minutes: int
    teacher_actions: list[str]
    student_actions: list[str]
    differentiation: str


class LLMObjective(BaseModel):
    bloom_level: BloomLevel
    verb: str
    text: str
    target_group: Literal["all", "support", "core", "extension"]


class LLMDraft(BaseModel):
    title: str
    objectives: list[LLMObjective]
    materials: list[str]
    phases: list[LLMPhase]
    grouping_notes: str
    exit_ticket: list[LLMExercise]
    worksheets: list[LLMWorksheet]


_DROP_KEYS = {"title", "default", "minimum", "maximum", "minLength", "maxLength", "description"}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema tightened for structured outputs (closed objects, no bounds)."""
    schema = copy.deepcopy(model.model_json_schema())

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            node = {k: walk(v) for k, v in node.items() if k not in _DROP_KEYS
                    or (k == "title" and isinstance(v, dict))}
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            return node
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    # keep property names called "title" (they are dicts of the property schema)
    return walk(schema)


SYSTEM_PROMPT = (
    "You are an instructional designer for a tutoring company. Produce one lesson plan with "
    "five phases in this order: Warm-up, Direct instruction, Guided practice, Independent "
    "practice, Exit ticket. Phase minutes must sum exactly to the lesson duration. Objectives "
    "must use measurable Bloom verbs and include at least one at Analyze or above. Write three "
    "worksheets: support (short sentences, one step, concrete), core (grade level) and extension "
    "(reasoning, justification, error analysis). Every exercise needs a correct answer key. "
    "Where an exercise matches one of these kinds, set kind and params_json so the answer can be "
    "recomputed: " + ", ".join(sorted(SOLVERS)) + ". Otherwise use kind 'free' and params_json '{}'. "
    "Use only original content; do not copy from published textbooks."
)


def build_user_prompt(req: LessonRequest) -> str:
    cp = req.class_profile
    return (f"Subject: {req.subject}\nGrade: {req.grade}\nTopic: {req.topic}\n"
            f"Learning objective: {req.learning_objective}\n"
            f"Duration: {req.duration_minutes} minutes\n"
            f"Class profile: {cp.support} support, {cp.core} core, {cp.extension} extension "
            f"learners\nItems per worksheet: {req.items_per_worksheet}\n"
            f"Exit ticket: 3 items.")


class LLMGenerationError(RuntimeError):
    pass


def _convert_exercise(raw: LLMExercise, idx: int, prefix: str = "Q") -> Exercise:
    try:
        params = json.loads(raw.params_json or "{}")
        if not isinstance(params, dict):
            params = {}
    except json.JSONDecodeError:
        params = {}
    kind = raw.kind if raw.kind in SOLVERS and params else "free"
    diff = difficulty_score(kind, params) if kind != "free" else 0.0
    return Exercise(id=f"{prefix}{idx}", prompt=raw.prompt, answer=raw.answer, kind=kind,
                    params=params if kind != "free" else {}, bloom_level=raw.bloom_level,
                    difficulty=diff)


def draft_to_package(draft: LLMDraft, req: LessonRequest, model: str) -> LessonPackage:
    plan = LessonPlan(
        title=draft.title, subject=req.subject, grade=req.grade, topic=req.topic,
        duration_minutes=req.duration_minutes,
        objectives=[Objective(**o.model_dump()) for o in draft.objectives],
        materials=draft.materials,
        phases=[Phase(**p.model_dump()) for p in draft.phases],
        grouping_notes=draft.grouping_notes,
        exit_ticket=[_convert_exercise(e, i, "E") for i, e in enumerate(draft.exit_ticket, 1)],
    )
    sheets = [Worksheet(level=w.level, title=w.title, instructions=w.instructions, hint=w.hint,
                        exercises=[_convert_exercise(e, i) for i, e in enumerate(w.exercises, 1)])
              for w in draft.worksheets]
    return LessonPackage(request=req, plan=plan, worksheets=sheets, backend=f"claude:{model}")


class ClaudeLessonGenerator:
    def __init__(self, client: Any = None, model: str = DEFAULT_MODEL, effort: str = "medium"):
        self.model = model
        self.effort = effort
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic  # optional dependency, only needed for live calls
            self._client = anthropic.Anthropic()
        return self._client

    def request_kwargs(self, req: LessonRequest) -> dict[str, Any]:
        return {
            "model": self.model,
            "max_tokens": 16000,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": build_user_prompt(req)}],
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": strict_schema(LLMDraft)},
            },
            # server-side fallback if the primary model declines the request
            "betas": ["server-side-fallback-2026-07-01"],
            "fallbacks": "default",
        }

    def generate(self, req: LessonRequest) -> LessonPackage:
        resp = self.client.beta.messages.create(**self.request_kwargs(req))
        if getattr(resp, "stop_reason", None) == "refusal":
            raise LLMGenerationError("model declined the request")
        if getattr(resp, "stop_reason", None) == "max_tokens":
            raise LLMGenerationError("output truncated at max_tokens")
        text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), None)
        if text is None:
            raise LLMGenerationError("no text block in response")
        try:
            draft = LLMDraft.model_validate_json(text)
        except ValidationError as exc:
            raise LLMGenerationError(f"response failed schema validation: {exc}") from exc
        return draft_to_package(draft, req, self.model)
