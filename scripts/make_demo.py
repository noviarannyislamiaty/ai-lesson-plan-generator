"""Generate sample outputs, run the benchmark and render the demo charts.

    python scripts/make_demo.py
Writes: outputs/<sample>.{md,html,docx,json,quality.json}, docs/*.png, docs/demo_results.json
"""
from __future__ import annotations

import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from lessonforge.exporters import export_all  # noqa: E402
from lessonforge.generator import generate_and_check, generate_package  # noqa: E402
from lessonforge.models import LessonRequest  # noqa: E402
from lessonforge.quality import check_package  # noqa: E402
from lessonforge.solvers import solve  # noqa: E402

DOCS, OUT = ROOT / "docs", ROOT / "outputs"
LEVEL_COLORS = {"support": "#3b82f6", "core": "#10b981", "extension": "#f59e0b"}
PHASE_COLORS = ["#64748b", "#3b82f6", "#10b981", "#f59e0b", "#a855f7"]


def load(p: Path) -> LessonRequest:
    return LessonRequest.model_validate(json.loads(p.read_text()))


def fmt(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".")


def benchmark(samples: list[Path], seeds: int = 200,
              durations=(30, 45, 60, 75, 90, 120)) -> dict:
    n = passed = items = 0
    times = []
    read = defaultdict(lambda: defaultdict(list))
    diff = defaultdict(lambda: defaultdict(list))
    for path in samples:
        base = load(path)
        for seed in range(seeds):
            for dur in durations:
                req = base.model_copy(update={"seed": seed, "duration_minutes": dur})
                t0 = time.perf_counter()
                pkg, rep = generate_and_check(req)
                times.append(time.perf_counter() - t0)
                n += 1
                passed += rep.passed
                items += rep.items_verified
                if dur == base.duration_minutes:
                    for lvl in ("support", "core", "extension"):
                        read[pkg.meta["topic_key"]][lvl].append(rep.readability[lvl])
                        diff[pkg.meta["topic_key"]][lvl].append(rep.difficulty[lvl])
    times.sort()
    return {
        "packages": n, "packages_passing_all_checks": passed,
        "answer_items_recomputed": items,
        "mean_ms_generate_and_check": round(1000 * mean(times), 2),
        "p95_ms_generate_and_check": round(1000 * times[int(0.95 * len(times))], 2),
        "readability_fk_by_topic": {t: {l: round(mean(v), 2) for l, v in d.items()}
                                    for t, d in read.items()},
        "difficulty_by_topic": {t: {l: round(mean(v), 2) for l, v in d.items()}
                                for t, d in diff.items()},
    }


def mutation_test(samples: list[Path], packages_per_topic: int = 100) -> dict:
    """Plant wrong answers (off-by-one, sign flip) and rewrite correct ones in another
    equivalent form (decimal) to measure detection and false-alarm rates."""
    rng = random.Random(2026)
    planted = caught = equiv = false_alarm = 0
    for path in samples:
        base = load(path)
        for seed in range(packages_per_topic):
            pkg = generate_package(base.model_copy(update={"seed": 1000 + seed}))
            ws = rng.choice(pkg.worksheets)
            ex = rng.choice(ws.exercises)
            truth = float(solve(ex.kind, ex.params))
            original = ex.answer
            # equivalent rewrite must NOT be flagged
            ex.answer = fmt(truth)
            equiv += 1
            false_alarm += bool(check_package(pkg).answer_errors)
            # planted errors MUST be flagged
            for wrong in (truth + 1, -truth if truth != 0 else 1.0, truth * 2 if truth else 2.0):
                ex.answer = fmt(wrong)
                planted += 1
                caught += bool(check_package(pkg).answer_errors)
            ex.answer = original
    return {"planted_errors": planted, "detected": caught,
            "detection_rate": round(caught / planted, 4),
            "equivalent_rewrites": equiv, "false_alarms": false_alarm}


def timeline_chart(pkg, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 2.9))
    start = 0
    for color, ph in zip(PHASE_COLORS, pkg.plan.phases):
        ax.barh(0, ph.minutes, left=start, color=color, edgecolor="white", height=0.55)
        ax.text(start + ph.minutes / 2, 0, f"{ph.name}\n{ph.minutes} min", ha="center",
                va="center", color="white", fontsize=9, fontweight="bold")
        start += ph.minutes
    ax.set_xlim(0, pkg.plan.duration_minutes)
    ax.set_yticks([])
    ax.set_xlabel("Minutes")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title(f"Generated lesson timeline: {pkg.plan.title}, "
                 f"{start}/{pkg.plan.duration_minutes} min allocated", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def gradient_chart(bench: dict, path: Path) -> None:
    topics = list(bench["difficulty_by_topic"])
    names = {"area_perimeter": "Area & Perimeter", "fractions": "Fractions",
             "linear_equations": "Linear Equations", "percentages": "Percentages"}
    labels = [names.get(t, t) for t in topics]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    width = 0.26
    for ax, key, title, ylabel in (
            (axes[0], "difficulty_by_topic", "Mean item difficulty score", "Difficulty (steps + size + context)"),
            (axes[1], "readability_fk_by_topic", "Worksheet text readability", "Flesch-Kincaid grade")):
        for j, lvl in enumerate(("support", "core", "extension")):
            vals = [bench[key][t][lvl] for t in topics]
            xs = [i + (j - 1) * width for i in range(len(topics))]
            bars = ax.bar(xs, vals, width, label=lvl.title(), color=LEVEL_COLORS[lvl])
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + (0.08 if v >= 0 else -0.4),
                        f"{v:.1f}", ha="center", fontsize=7.5)
        ax.set_xticks(range(len(topics)), labels, fontsize=9)
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_ylabel(ylabel)
        ax.axhline(0, color="#94a3b8", lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    handles, lbls = axes[0].get_legend_handles_labels()
    fig.legend(handles, lbls, loc="upper right", ncol=3, frameon=False, title=None)
    fig.suptitle("Differentiation gradient across 200 seeded packages per topic", x=0.01,
                 ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    samples = sorted((ROOT / "samples").glob("*.json"))
    sample_results = {}
    for p in samples:
        pkg, rep = generate_and_check(load(p))
        export_all(pkg, OUT, p.stem)
        (OUT / f"{p.stem}.quality.json").write_text(json.dumps(rep.to_dict(), indent=2))
        sample_results[p.stem] = {"score": rep.score, "passed": rep.passed,
                                  "items_verified": rep.items_verified,
                                  "readability": rep.readability, "difficulty": rep.difficulty}
        if p.stem == "fractions_grade5":
            timeline_chart(pkg, DOCS / "lesson_timeline.png")
    bench = benchmark(samples)
    mut = mutation_test(samples)
    gradient_chart(bench, DOCS / "differentiation_gradient.png")
    results = {"samples": sample_results, "benchmark": bench, "mutation_test": mut}
    (DOCS / "demo_results.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
