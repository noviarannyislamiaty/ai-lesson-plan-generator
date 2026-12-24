"""LessonForge: lesson plan + differentiated worksheet generator."""
from .models import ClassProfile, LessonRequest, LessonPackage
from .generator import generate_package

__all__ = ["ClassProfile", "LessonRequest", "LessonPackage", "generate_package"]
__version__ = "1.0.0"
