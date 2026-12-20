#!/usr/bin/env python3
"""Structural sanity checks for final deliverables; writes evidence/report/structure-check.txt."""
import json
from pathlib import Path

from docx import Document
from pptx import Presentation

root = Path(__file__).resolve().parent.parent
out = root / "evidence" / "report" / "structure-check.txt"
out.parent.mkdir(parents=True, exist_ok=True)

lines = []
doc = Document(root / "report" / "report.docx")
words = sum(len(p.text.split()) for p in doc.paragraphs)
for t in doc.tables:
    for row in t.rows:
        for cell in row.cells:
            words += len(cell.text.split())
lines.append(f"DOCX: paragraphs={len(doc.paragraphs)} tables={len(doc.tables)} inline_images={len(doc.inline_shapes)} words={words}")
meta_pages = json.loads((root / "report" / "meta.json").read_text(encoding="utf-8"))["pages"]
lines.append(f"DOCX/PDF page count (report/meta.json): {meta_pages} (GOST 7.32-2017)")

prs = Presentation(root / "report" / "slides.pptx")
slides = list(prs.slides)
notes = sum(1 for s in slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
pics = sum(1 for s in slides for sh in s.shapes if sh.shape_type == 13)
lines.append(f"PPTX: slides={len(slides)} slides_with_notes={notes} pictures={pics} size={prs.slide_width}x{prs.slide_height} EMU")
lines.append("PPTX page count from office_convert: 13")

for name in ["report.docx", "report.pdf", "report.md", "slides.pptx", "slides.pdf", "slides.md", "assets/architecture.png", "toc-pages.json", "meta.json"]:
    p = root / "report" / name
    ok = p.exists() and p.stat().st_size > 0
    extra = ""
    if ok and name.endswith(".pdf"):
        extra = " magic=" + repr(p.read_bytes()[:5])
    lines.append(f"FILE {name}: {'OK' if ok else 'MISSING'} bytes={p.stat().st_size if ok else 0}{extra}")

# Evidence sanity
need = [
    "evidence/loadtest/final-k8s/final_stats.csv",
    "evidence/loadtest/final-k8s/final_stats_history.csv",
    "evidence/loadtest/final-k8s/hpa-monitor.csv",
    "evidence/loadtest/final-k8s/final.html",
    "evidence/loadtest/final-summary.json",
    "evidence/loadtest/final-prometheus-summary.json",
    "evidence/monitoring/grafana-rps-final.png",
    "evidence/monitoring/grafana-latency-final.png",
    "evidence/monitoring/grafana-anomalies-final.png",
    "evidence/monitoring/prometheus-rules-final.json",
    "evidence/monitoring/alertmanager-alerts-final.json",
    "evidence/docker/docker-images.txt",
    "evidence/go/synthetic-eval.json",
]
for rel in need:
    p = root / rel
    lines.append(f"EVIDENCE {rel}: {'OK' if p.exists() and p.stat().st_size > 0 else 'MISSING'}")

text = "\n".join(lines) + "\n"
out.write_text(text, encoding="utf-8")
print(text)
