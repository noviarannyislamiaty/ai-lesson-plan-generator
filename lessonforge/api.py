"""FastAPI service: POST /generate returns the package, quality report and rendered outputs."""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from .content_bank import TOPICS, UnsupportedTopic
from .exporters import to_html, to_markdown
from .generator import generate_and_check
from .models import LessonPackage, LessonRequest

app = FastAPI(title="LessonForge - Lesson Plan & Differentiated Worksheet Maker", version="1.0.0")


class GenerateResponse(BaseModel):
    package: LessonPackage
    quality: dict


def _run(req: LessonRequest, backend: str):
    try:
        return generate_and_check(req, backend=backend)
    except UnsupportedTopic as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "offline_topics": sorted(TOPICS)}


@app.post("/generate", response_model=GenerateResponse)
def generate(req: LessonRequest, backend: Literal["offline", "claude"] = "offline"):
    pkg, report = _run(req, backend)
    return GenerateResponse(package=pkg, quality=report.to_dict())


@app.post("/generate/markdown", response_class=PlainTextResponse)
def generate_markdown(req: LessonRequest):
    pkg, _ = _run(req, "offline")
    return to_markdown(pkg)


@app.post("/generate/html", response_class=HTMLResponse)
def generate_html(req: LessonRequest):
    pkg, _ = _run(req, "offline")
    return to_html(pkg)
