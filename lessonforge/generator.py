"""Backend selection: offline template engine (default) or Claude adapter."""
from __future__ import annotations

from typing import Any

from .models import LessonPackage, LessonRequest
from .planner import build_offline_package
from .quality import QualityReport, check_package


def generate_package(req: LessonRequest, backend: str = "offline",
                     llm_client: Any = None) -> LessonPackage:
    if backend == "offline":
        return build_offline_package(req)
    if backend == "claude":
        from .llm_adapter import ClaudeLessonGenerator
        return ClaudeLessonGenerator(client=llm_client).generate(req)
    raise ValueError(f"unknown backend '{backend}' (use 'offline' or 'claude')")


def generate_and_check(req: LessonRequest, backend: str = "offline",
                       llm_client: Any = None) -> tuple[LessonPackage, QualityReport]:
    pkg = generate_package(req, backend=backend, llm_client=llm_client)
    report = check_package(pkg)
    pkg.meta["quality_score"] = report.score
    return pkg, report
