"""Pydantic schemas shared by the offline engine, the LLM adapter, the API and the exporters."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

BloomLevel = Literal["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
BLOOM_ORDER: list[str] = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
WorksheetLevel = Literal["support", "core", "extension"]
LEVELS: list[str] = ["support", "core", "extension"]
PhaseName = Literal[
    "Warm-up", "Direct instruction", "Guided practice", "Independent practice", "Exit ticket"
]
PHASE_ORDER: list[str] = [
    "Warm-up", "Direct instruction", "Guided practice", "Independent practice", "Exit ticket"
]


class ClassProfile(BaseModel):
    """How many learners sit at each readiness level."""

    support: int = Field(ge=0, le=60, description="Learners who need scaffolding")
    core: int = Field(ge=0, le=60, description="Learners working at grade level")
    extension: int = Field(ge=0, le=60, description="Learners ready for a stretch")

    @model_validator(mode="after")
    def _non_empty(self) -> "ClassProfile":
        if self.support + self.core + self.extension == 0:
            raise ValueError("class profile must contain at least one learner")
        return self

    @property
    def total(self) -> int:
        return self.support + self.core + self.extension


class LessonRequest(BaseModel):
    subject: str = Field(min_length=2, max_length=60)
    grade: int = Field(ge=3, le=10)
    topic: str = Field(min_length=2, max_length=80)
    learning_objective: str = Field(min_length=5, max_length=300)
    duration_minutes: int = Field(ge=30, le=120)
    class_profile: ClassProfile
    items_per_worksheet: int = Field(default=6, ge=3, le=15)
    seed: int = Field(default=42, description="Seed so the offline engine is reproducible")
    client_name: str = Field(default="Brightpath Tutoring Co. (fictional)", max_length=80)


class Objective(BaseModel):
    bloom_level: BloomLevel
    verb: str
    text: str
    target_group: Literal["all", "support", "core", "extension"] = "all"


class Phase(BaseModel):
    name: PhaseName
    minutes: int = Field(ge=1)
    teacher_actions: list[str]
    student_actions: list[str]
    differentiation: str = ""


class Exercise(BaseModel):
    id: str
    prompt: str
    answer: str
    kind: str = Field(description="Generator key; 'free' means not machine-checkable")
    params: dict[str, Any] = Field(default_factory=dict)
    bloom_level: BloomLevel = "Apply"
    difficulty: float = Field(default=0.0, ge=0)


class Worksheet(BaseModel):
    level: WorksheetLevel
    title: str
    instructions: str
    hint: str = ""
    exercises: list[Exercise]

    @field_validator("exercises")
    @classmethod
    def _has_items(cls, v: list[Exercise]) -> list[Exercise]:
        if not v:
            raise ValueError("worksheet needs at least one exercise")
        return v


class LessonPlan(BaseModel):
    title: str
    subject: str
    grade: int
    topic: str
    duration_minutes: int
    objectives: list[Objective]
    materials: list[str]
    phases: list[Phase]
    grouping_notes: str
    exit_ticket: list[Exercise]


class LessonPackage(BaseModel):
    request: LessonRequest
    plan: LessonPlan
    worksheets: list[Worksheet]
    backend: str = "offline-template"
    meta: dict[str, Any] = Field(default_factory=dict)

    def worksheet(self, level: str) -> Worksheet:
        for ws in self.worksheets:
            if ws.level == level:
                return ws
        raise KeyError(level)
