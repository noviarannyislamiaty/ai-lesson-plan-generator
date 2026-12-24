import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lessonforge.models import LessonRequest  # noqa: E402

SAMPLES = sorted((ROOT / "samples").glob("*.json"))


@pytest.fixture
def base_request() -> LessonRequest:
    return LessonRequest.model_validate(json.loads((ROOT / "samples" / "fractions_grade5.json").read_text()))


def load_sample(path: Path) -> LessonRequest:
    return LessonRequest.model_validate(json.loads(path.read_text()))
