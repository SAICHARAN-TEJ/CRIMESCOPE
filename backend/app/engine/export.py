"""CrimeScope — a case report as a Word file."""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime
from typing import Any

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import Pt

from app.core.config import get_settings
from app.engine.text import clean_text

_LABEL = re.compile(r"^\[?Source:\s*|\]$")


def _source(value: Any) -> str:
    return _LABEL.sub("", str(value or ""))


def _quote(doc, quote: str, source: str, found: bool = True) -> None:
    """Yellow has one meaning in the app and here: these words are in the evidence."""
    if not quote:
        return
    line = doc.add_paragraph(style="List Bullet")
    run = line.add_run(clean_text(quote))
    if found:
        run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        line.add_run(f"  ({clean_text(_source(source)) or 'source not named'})").italic = True
    else:
        line.add_run("  (these words were not found in the evidence)").bold = True


def report_docx(job_id: str, question: str, result: dict[str, Any], exported_by: str) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)

    def text(value: Any, style: str | None = None) -> None:
        for part in clean_text(str(value or "")).split("\n"):
            if part.strip():
                doc.add_paragraph(part.strip(), style=style)

    report = result.get("report") or {}
    doc.add_heading(clean_text(question) or "Case report", 0)
    now = datetime.now(UTC).strftime("%d %B %Y, %H:%M UTC")
    text(f"Case {job_id}. Exported by {exported_by} on {now} with {get_settings().product_name}.")
    text(
        "Prepared with the help of AI, which can be wrong. Highlighted words were found in the "
        "evidence by an exact search. Check every finding against the original before relying on it."
    )

    if result.get("warnings"):
        doc.add_heading("Parts of this case are missing", 1)
        for w in result["warnings"]:
            text(w, "List Bullet")

    doc.add_heading("Summary", 1)
    text(report.get("summary") or "No written report was made for this case.")

    if result.get("contradictions"):
        doc.add_heading("Contradictions", 1)
        for c in result["contradictions"]:
            doc.add_heading(clean_text(c["topic"]), 2)
            text(c["explanation"])
            for side in (c["first"], c["second"]):
                _quote(doc, side["quote"], side.get("source", ""))

    if report.get("key_findings"):
        doc.add_heading("Findings", 1)
        for f in report["key_findings"]:
            text(f["finding"])
            _quote(doc, f.get("quote", ""), f.get("source", ""), bool(f.get("verified")))

    if report.get("timeline"):
        doc.add_heading("Timeline", 1)
        table = doc.add_table(rows=1, cols=3, style="Light Grid Accent 1")
        for cell, name in zip(table.rows[0].cells, ("Time", "Event", "Source"), strict=True):
            cell.text = name
        for t in report["timeline"]:
            row = table.add_row().cells
            row[0].text = clean_text(t.get("time") or "Unknown")
            row[1].text, row[2].text = clean_text(t["event"]), clean_text(_source(t.get("source")))

    for key, title in (("evidence_gaps", "Still unknown"), ("recommended_actions", "Next steps")):
        if report.get(key):
            doc.add_heading(title, 1)
            for item in report[key]:
                text(item, "List Bullet")

    doc.add_heading("Evidence files", 1)
    text("The SHA-256 fingerprint was taken when the file arrived. A changed file has another one.")
    for e in result.get("evidence") or []:
        text(e.get("filename", "?"), "List Bullet")
        text(f"SHA-256: {e['sha256']}" if e.get("sha256") else e.get("error") or "Not read")

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
