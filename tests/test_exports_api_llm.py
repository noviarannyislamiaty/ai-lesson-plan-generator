import json
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi.testclient import TestClient

from lessonforge.api import app
from lessonforge.cli import main as cli_main
from lessonforge.exporters import export_all, to_html, to_markdown
from lessonforge.generator import generate_and_check, generate_package
from lessonforge.llm_adapter import (ClaudeLessonGenerator, LLMDraft, LLMGenerationError,
                                     strict_schema)
from lessonforge.quality import check_package

from conftest import ROOT


def test_markdown_contains_all_sections(base_request):
    md = to_markdown(generate_package(base_request))
    for heading in ["## Learning objectives", "## Lesson sequence", "Worksheet A - Support",
                    "Worksheet B - Core", "Worksheet C - Extension", "## Answer keys"]:
        assert heading in md
    assert "| **Total** | **60** |" in md


def test_markdown_without_answers(base_request):
    pkg = generate_package(base_request)
    md = to_markdown(pkg, include_answers=False)
    assert "Answer keys" not in md


def test_html_is_escaped_and_complete(base_request):
    pkg = generate_package(base_request)
    pkg.plan.grouping_notes = "<script>alert(1)</script>"
    out = to_html(pkg)
    assert out.startswith("<!DOCTYPE html>")
    assert "<script>alert" not in out
    assert out.count("class='sheet") == 3


def test_docx_export(tmp_path, base_request):
    paths = export_all(generate_package(base_request), tmp_path, "lesson")
    doc = Document(paths["docx"])
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Worksheet C - Extension" in text
    assert "Answer keys (teacher copy)" in text
    assert len(doc.tables) == 1 and len(doc.tables[0].rows) == 7  # header + 5 phases + total
    assert json.loads(paths["json"].read_text())["backend"] == "offline-template"


def test_cli_writes_outputs(tmp_path, capsys):
    code = cli_main([str(ROOT / "samples" / "linear_equations_grade8.json"), "--out", str(tmp_path),
                     "--strict"])
    assert code == 0
    assert (tmp_path / "linear_equations_grade8.docx").exists()
    assert "PASS" in capsys.readouterr().out


api = TestClient(app)


def test_api_health():
    r = api.get("/health")
    assert r.status_code == 200 and "fractions" in r.json()["offline_topics"]


def test_api_generate(base_request):
    r = api.post("/generate", json=base_request.model_dump())
    assert r.status_code == 200
    body = r.json()
    assert body["quality"]["passed"] is True
    assert len(body["package"]["worksheets"]) == 3


def test_api_unsupported_topic(base_request):
    data = base_request.model_dump()
    data["topic"] = "The water cycle"
    assert api.post("/generate", json=data).status_code == 422


def test_api_validation_error(base_request):
    data = base_request.model_dump()
    data["grade"] = 99
    assert api.post("/generate", json=data).status_code == 422


def test_api_markdown(base_request):
    r = api.post("/generate/markdown", json=base_request.model_dump())
    assert r.status_code == 200 and r.text.startswith("# ")


# ---------------------------------------------------------------- Claude adapter (fake client)
def _draft_from_offline(req) -> dict:
    pkg = generate_package(req)

    def ex(e):
        return {"prompt": e.prompt, "answer": e.answer, "bloom_level": e.bloom_level,
                "kind": e.kind, "params_json": json.dumps(e.params)}
    return {
        "title": pkg.plan.title,
        "objectives": [o.model_dump() for o in pkg.plan.objectives],
        "materials": pkg.plan.materials,
        "phases": [p.model_dump() for p in pkg.plan.phases],
        "grouping_notes": pkg.plan.grouping_notes,
        "exit_ticket": [ex(e) for e in pkg.plan.exit_ticket],
        "worksheets": [{"level": w.level, "title": w.title, "instructions": w.instructions,
                        "hint": w.hint, "exercises": [ex(e) for e in w.exercises]}
                       for w in pkg.worksheets],
    }


class FakeClient:
    def __init__(self, text, stop_reason="end_turn"):
        self.calls = []
        resp = SimpleNamespace(stop_reason=stop_reason,
                               content=[SimpleNamespace(type="text", text=text)])
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self._resp = resp

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._resp


def test_strict_schema_is_closed():
    schema = strict_schema(LLMDraft)
    assert schema["additionalProperties"] is False
    ex = schema["$defs"]["LLMExercise"]
    assert ex["additionalProperties"] is False
    assert set(ex["required"]) == set(ex["properties"])
    assert "title" in schema["properties"]  # property named 'title' survives


def test_llm_adapter_parses_and_validates(base_request):
    fake = FakeClient(json.dumps(_draft_from_offline(base_request)))
    pkg, report = generate_and_check(base_request, backend="claude", llm_client=fake)
    assert pkg.backend == "claude:claude-opus-5-5"
    assert report.passed
    sent = fake.calls[0]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert "Grade: 5" in sent["messages"][0]["content"]


def test_llm_wrong_answer_is_caught(base_request):
    draft = _draft_from_offline(base_request)
    draft["worksheets"][2]["exercises"][0]["answer"] = "42"
    pkg = ClaudeLessonGenerator(client=FakeClient(json.dumps(draft))).generate(base_request)
    rep = check_package(pkg)
    assert rep.answer_errors and rep.answer_errors[0]["sheet"] == "extension"


def test_llm_free_items_marked_unverifiable(base_request):
    draft = _draft_from_offline(base_request)
    draft["worksheets"][0]["exercises"][0].update(kind="free", params_json="{}")
    pkg = ClaudeLessonGenerator(client=FakeClient(json.dumps(draft))).generate(base_request)
    assert check_package(pkg).items_unverifiable == 1


def test_llm_invalid_json_raises(base_request):
    gen = ClaudeLessonGenerator(client=FakeClient('{"title": "x"}'))
    with pytest.raises(LLMGenerationError):
        gen.generate(base_request)


def test_llm_refusal_raises(base_request):
    gen = ClaudeLessonGenerator(client=FakeClient("", stop_reason="refusal"))
    with pytest.raises(LLMGenerationError):
        gen.generate(base_request)
