import pytest
from pydantic import ValidationError

from lessonforge.content_bank import UnsupportedTopic, resolve_topic
from lessonforge.generator import generate_package
from lessonforge.models import PHASE_ORDER, ClassProfile, LessonRequest
from lessonforge.planner import allocate_minutes

from conftest import SAMPLES, load_sample


@pytest.mark.parametrize("duration", [30, 35, 41, 45, 50, 60, 75, 90, 97, 120])
def test_allocation_sums_exactly(duration):
    alloc = allocate_minutes(duration)
    assert sum(alloc.values()) == duration
    assert min(alloc.values()) >= 4


def test_allocation_rejects_too_short():
    with pytest.raises(ValueError):
        allocate_minutes(10)


def test_independent_practice_is_longest_phase():
    alloc = allocate_minutes(60)
    assert max(alloc, key=alloc.get) == "Independent practice"


@pytest.mark.parametrize("topic,key", [
    ("Adding fractions", "fractions"), ("Solving linear equations", "linear_equations"),
    ("Area of a triangle", "area_perimeter"), ("Percentage discounts", "percentages")])
def test_topic_resolution(topic, key):
    assert resolve_topic(topic).key == key


def test_unknown_topic_raises():
    with pytest.raises(UnsupportedTopic):
        resolve_topic("Photosynthesis")


def test_request_validation_rejects_bad_duration(base_request):
    data = base_request.model_dump()
    data["duration_minutes"] = 10
    with pytest.raises(ValidationError):
        LessonRequest.model_validate(data)


def test_empty_class_profile_rejected():
    with pytest.raises(ValidationError):
        ClassProfile(support=0, core=0, extension=0)


def test_offline_is_deterministic(base_request):
    a = generate_package(base_request).model_dump()
    b = generate_package(base_request).model_dump()
    assert a == b


def test_different_seed_changes_items(base_request):
    a = generate_package(base_request)
    other = base_request.model_copy(update={"seed": base_request.seed + 1})
    b = generate_package(other)
    assert [e.prompt for e in a.worksheet("core").exercises] != \
           [e.prompt for e in b.worksheet("core").exercises]


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_package_structure(path):
    req = load_sample(path)
    pkg = generate_package(req)
    assert [p.name for p in pkg.plan.phases] == PHASE_ORDER
    assert sum(p.minutes for p in pkg.plan.phases) == req.duration_minutes
    assert [w.level for w in pkg.worksheets] == ["support", "core", "extension"]
    for ws in pkg.worksheets:
        assert len(ws.exercises) == req.items_per_worksheet
        assert len({e.prompt for e in ws.exercises}) == len(ws.exercises)
    assert len(pkg.plan.exit_ticket) == 3


def test_class_profile_appears_in_grouping(base_request):
    pkg = generate_package(base_request)
    cp = base_request.class_profile
    assert f"{cp.support} support" in pkg.plan.grouping_notes
    assert str(cp.total) in pkg.plan.grouping_notes


def test_unknown_backend_raises(base_request):
    with pytest.raises(ValueError):
        generate_package(base_request, backend="gpt")
