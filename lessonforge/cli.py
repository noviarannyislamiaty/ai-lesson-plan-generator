"""Command-line entry point.

    python -m lessonforge.cli samples/fractions_grade5.json --out outputs
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .content_bank import UnsupportedTopic
from .exporters import export_all
from .generator import generate_and_check
from .models import LessonRequest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate a lesson plan + 3 differentiated worksheets")
    ap.add_argument("request", help="Path to a LessonRequest JSON file")
    ap.add_argument("--out", default="outputs", help="Output folder")
    ap.add_argument("--backend", choices=["offline", "claude"], default="offline")
    ap.add_argument("--seed", type=int, default=None, help="Override the request seed")
    ap.add_argument("--strict", action="store_true", help="Exit 2 if any quality check fails")
    args = ap.parse_args(argv)

    data = json.loads(Path(args.request).read_text(encoding="utf-8"))
    if args.seed is not None:
        data["seed"] = args.seed
    req = LessonRequest.model_validate(data)
    try:
        pkg, report = generate_and_check(req, backend=args.backend)
    except UnsupportedTopic as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    stem = Path(args.request).stem
    paths = export_all(pkg, args.out, stem)
    (Path(args.out) / f"{stem}.quality.json").write_text(
        json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    print(f"{pkg.plan.title} -> quality {report.score:.0%} "
          f"({'PASS' if report.passed else 'FAIL'})")
    for c in report.checks:
        print(f"  [{'x' if c.passed else ' '}] {c.name}: {c.detail}")
    for kind, p in paths.items():
        print(f"  {kind:8s} {p}")
    return 2 if (args.strict and not report.passed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
