"""Export a LessonPackage to Markdown, standalone HTML and DOCX."""
from __future__ import annotations

import html
from pathlib import Path

from .models import LessonPackage

LEVEL_LABEL = {"support": "Worksheet A - Support", "core": "Worksheet B - Core",
               "extension": "Worksheet C - Extension"}


def to_markdown(pkg: LessonPackage, include_answers: bool = True) -> str:
    p, r = pkg.plan, pkg.request
    out = [f"# {p.title}", "",
           f"*Prepared for {r.client_name} | {p.subject} | Grade {p.grade} | "
           f"{p.duration_minutes} minutes | backend: {pkg.backend}*", "",
           "## Learning objectives", ""]
    for o in p.objectives:
        out.append(f"- **{o.bloom_level}** ({o.target_group}): {o.text}")
    out += ["", "## Materials", ""] + [f"- {m}" for m in p.materials]
    out += ["", "## Lesson sequence", "", "| Phase | Minutes | Teacher | Students | Differentiation |",
            "|---|---:|---|---|---|"]
    for ph in p.phases:
        out.append(f"| {ph.name} | {ph.minutes} | {'<br>'.join(ph.teacher_actions)} | "
                   f"{'<br>'.join(ph.student_actions)} | {ph.differentiation} |")
    out.append(f"| **Total** | **{sum(ph.minutes for ph in p.phases)}** | | | |")
    out += ["", "## Grouping", "", p.grouping_notes, "", "## Exit ticket", ""]
    out += [f"{i}. {e.prompt}" for i, e in enumerate(p.exit_ticket, 1)]
    for ws in pkg.worksheets:
        out += ["", f"## {LEVEL_LABEL[ws.level]}: {ws.title}", "", f"_{ws.instructions}_", ""]
        if ws.hint:
            out += [f"> Hint: {ws.hint}", ""]
        out += [f"{i}. {e.prompt}" for i, e in enumerate(ws.exercises, 1)]
    if include_answers:
        out += ["", "## Answer keys", "", "**Exit ticket:** " +
                "; ".join(f"{i}) {e.answer}" for i, e in enumerate(p.exit_ticket, 1))]
        for ws in pkg.worksheets:
            out.append(f"\n**{LEVEL_LABEL[ws.level]}:** " +
                       "; ".join(f"{i}) {e.answer}" for i, e in enumerate(ws.exercises, 1)))
    return "\n".join(out) + "\n"


def to_html(pkg: LessonPackage, include_answers: bool = True) -> str:
    p, r = pkg.plan, pkg.request
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(ph.name)}</td><td class='num'>{ph.minutes}</td>"
        f"<td>{'<br>'.join(e(a) for a in ph.teacher_actions)}</td>"
        f"<td>{'<br>'.join(e(a) for a in ph.student_actions)}</td>"
        f"<td>{e(ph.differentiation)}</td></tr>" for ph in p.phases)
    sheets = ""
    for ws in pkg.worksheets:
        items = "".join(f"<li>{e(x.prompt)}<div class='line'></div></li>" for x in ws.exercises)
        sheets += (f"<section class='sheet {ws.level}'><h2>{e(LEVEL_LABEL[ws.level])}</h2>"
                   f"<p><em>{e(ws.instructions)}</em></p><p class='hint'>{e(ws.hint)}</p>"
                   f"<ol>{items}</ol></section>")
    keys = ""
    if include_answers:
        keys = "<section><h2>Answer keys</h2>" + "".join(
            f"<p><strong>{e(LEVEL_LABEL[ws.level])}:</strong> "
            + "; ".join(f"{i}) {e(x.answer)}" for i, x in enumerate(ws.exercises, 1)) + "</p>"
            for ws in pkg.worksheets) + "</section>"
    objectives = "".join(f"<li><b>{e(o.bloom_level)}</b> ({e(o.target_group)}): {e(o.text)}</li>"
                         for o in p.objectives)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{e(p.title)}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;color:#1f2933;line-height:1.45}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #cbd2d9;padding:6px;vertical-align:top}}
th{{background:#f0f4f8}}.num{{text-align:right}}.sheet{{border-top:3px solid #52606d;margin-top:2rem}}
.sheet.support{{border-color:#3b82f6}}.sheet.core{{border-color:#10b981}}.sheet.extension{{border-color:#f59e0b}}
.line{{border-bottom:1px dotted #9aa5b1;height:1.6rem}}.hint{{color:#52606d}}
@media print{{.sheet{{page-break-before:always}}}}
</style></head><body>
<h1>{e(p.title)}</h1>
<p><em>Prepared for {e(r.client_name)} | {e(p.subject)} | Grade {p.grade} | {p.duration_minutes} minutes</em></p>
<h2>Learning objectives</h2><ul>{objectives}</ul>
<h2>Lesson sequence</h2>
<table><tr><th>Phase</th><th>Min</th><th>Teacher</th><th>Students</th><th>Differentiation</th></tr>{rows}
<tr><th>Total</th><th class='num'>{sum(ph.minutes for ph in p.phases)}</th><th colspan='3'></th></tr></table>
<h2>Grouping</h2><p>{e(p.grouping_notes)}</p>
<h2>Exit ticket</h2><ol>{''.join(f'<li>{e(x.prompt)}</li>' for x in p.exit_ticket)}</ol>
{sheets}{keys}
</body></html>
"""


def to_docx(pkg: LessonPackage, path: str | Path, include_answers: bool = True) -> Path:
    from docx import Document
    from docx.shared import Pt

    p, r = pkg.plan, pkg.request
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(p.title, level=0)
    doc.add_paragraph(f"Prepared for {r.client_name} | {p.subject} | Grade {p.grade} | "
                      f"{p.duration_minutes} minutes")
    doc.add_heading("Learning objectives", level=1)
    for o in p.objectives:
        doc.add_paragraph(f"[{o.bloom_level}] ({o.target_group}) {o.text}", style="List Bullet")
    doc.add_heading("Materials", level=1)
    for m in p.materials:
        doc.add_paragraph(m, style="List Bullet")
    doc.add_heading("Lesson sequence", level=1)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, ["Phase", "Minutes", "Teacher / Students",
                                                  "Differentiation"]):
        cell.text = label
    for ph in p.phases:
        row = table.add_row().cells
        row[0].text, row[1].text = ph.name, str(ph.minutes)
        row[2].text = "Teacher: " + " ".join(ph.teacher_actions) + "\nStudents: " + \
            " ".join(ph.student_actions)
        row[3].text = ph.differentiation
    total = table.add_row().cells
    total[0].text, total[1].text = "Total", str(sum(ph.minutes for ph in p.phases))
    doc.add_heading("Grouping", level=1)
    doc.add_paragraph(p.grouping_notes)
    doc.add_heading("Exit ticket", level=1)
    for x in p.exit_ticket:
        doc.add_paragraph(x.prompt, style="List Number")
    for ws in pkg.worksheets:
        doc.add_page_break()
        doc.add_heading(f"{LEVEL_LABEL[ws.level]}: {ws.title}", level=1)
        doc.add_paragraph("Name: ____________________   Date: __________")
        doc.add_paragraph().add_run(ws.instructions).italic = True
        if ws.hint:
            doc.add_paragraph(f"Hint: {ws.hint}")
        for i, x in enumerate(ws.exercises, 1):
            doc.add_paragraph(f"{i}. {x.prompt}")
            doc.add_paragraph("Answer: ______________________________")
    if include_answers:
        doc.add_page_break()
        doc.add_heading("Answer keys (teacher copy)", level=1)
        doc.add_paragraph("Exit ticket: " + "; ".join(
            f"{i}) {x.answer}" for i, x in enumerate(p.exit_ticket, 1)))
        for ws in pkg.worksheets:
            doc.add_paragraph(f"{LEVEL_LABEL[ws.level]}: " + "; ".join(
                f"{i}) {x.answer}" for i, x in enumerate(ws.exercises, 1)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def export_all(pkg: LessonPackage, out_dir: str | Path, stem: str) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md = out / f"{stem}.md"
    md.write_text(to_markdown(pkg), encoding="utf-8")
    ht = out / f"{stem}.html"
    ht.write_text(to_html(pkg), encoding="utf-8")
    dx = to_docx(pkg, out / f"{stem}.docx")
    js = out / f"{stem}.json"
    js.write_text(pkg.model_dump_json(indent=2), encoding="utf-8")
    return {"markdown": md, "html": ht, "docx": dx, "json": js}
