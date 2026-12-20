#!/usr/bin/env python3
"""Validate the GOST 7.32-2017 report and write evidence/report/gost-check.txt."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "report"
sys.path.insert(0, str(ROOT / "tools" / "reportdeps"))
from pypdf import PdfReader  # type: ignore
from docx import Document
from docx.shared import Cm

doc = Document(REPORT / "report.docx")
sec = doc.sections[0]
normal = doc.styles["Normal"]
lines = []


def check(name, ok, detail=""):
    lines.append(f"{'OK  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""))
    return ok


check("A4 page size", abs(sec.page_width.cm - 21.0) < 0.1 and abs(sec.page_height.cm - 29.7) < 0.1)
check("margins L/R/T/B = 30/15/20/20 mm", all(abs(x - y) < 0.05 for x, y in [
    (sec.left_margin.cm, 3.0), (sec.right_margin.cm, 1.5), (sec.top_margin.cm, 2.0), (sec.bottom_margin.cm, 2.0)
]))
check("Normal font Times New Roman 12 pt", normal.font.name == "Times New Roman" and normal.font.size.pt == 12)
check("Normal line spacing 1.5", normal.paragraph_format.line_spacing == 1.5)
check("Normal first-line indent 1.25 cm", abs(normal.paragraph_format.first_line_indent.cm - 1.25) < 0.05)
check("Footer field PAGE present", "PAGE" in sec.footer._element.xml)
check("Different first-page footer (no page number on title page)", sec.different_first_page_header_footer is True)

# Structural elements and sections: check heading text and page-break-before flags.
texts = [p.text for p in doc.paragraphs]
for heading in ["РЕФЕРАТ", "СОДЕРЖАНИЕ", "ВВЕДЕНИЕ", "ЗАКЛЮЧЕНИЕ", "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", "ПРИЛОЖЕНИЕ А"]:
    p = next((p for p in doc.paragraphs if p.text == heading), None)
    check(f"heading {heading} present", p is not None)
    if p:
        check(f"heading {heading} new page", bool(p.paragraph_format.page_break_before))
for heading in ["1 Архитектура и реализация сервиса", "2 Контейнеризация, развертывание и мониторинг", "3 Нагрузочное тестирование и анализ результатов"]:
    p = next((p for p in doc.paragraphs if p.text == heading), None)
    check(f"section {heading} new page", bool(p and p.paragraph_format.page_break_before))

check("tables = 5", len(doc.tables) == 5, str(len(doc.tables)))
check("figures = 3", len(doc.inline_shapes) == 3, str(len(doc.inline_shapes)))
check("TOC entries = 16", (REPORT / "toc-entries.json").exists() and len(json.loads((REPORT / "toc-entries.json").read_text(encoding="utf-8"))) == 16)

reader = PdfReader(str(REPORT / "report.pdf"))
pdf_pages = len(reader.pages)
meta_pages = json.loads((REPORT / "meta.json").read_text(encoding="utf-8"))["pages"]
check("PDF pages match meta.json", pdf_pages == meta_pages == 13, f"pdf={pdf_pages} meta={meta_pages}")
page2 = re.sub(r"\s+", " ", reader.pages[1].extract_text() or "")
check("abstract volume line", f"Отчёт: {pdf_pages} с., 5 табл., 3 рис., 11 источников, 1 приложение." in page2)
toc_map = json.loads((REPORT / "toc-pages.json").read_text(encoding="utf-8"))
toc_text = re.sub(r"\s+", " ", reader.pages[2].extract_text() or "")
for title, pg in list(toc_map.items())[:6] + list(toc_map.items())[-4:]:
    check(f"TOC page for {title}", re.search(re.escape(title) + r"[ .]*" + str(pg) + r"(?:\D|$)", toc_text) is not None)

# Search for phrases that should not be in a human-authored GOST report.
full_text = "\n".join(texts) + "\n" + (REPORT / "report.md").read_text(encoding="utf-8")
forbidden = ["DSH", "LLM", "песочниц", "браузер", "скриншот", "доказательств", "артефакт", "сырые", "сессия", "агент", "нейросет", "ChatGPT", "сгенерирован", "языковая модель", "в этой сессии", "требование", "критери", "приёмк", "оценивалось", "оценённых"]
found = []
for word in forbidden:
    if word.lower() in full_text.lower():
        found.append(word)
check("no report-production/AI phrases", not found, ", ".join(found) if found else "none")
# All hyphenated "ИИ-" occurrences should be the project term "ИИ-оптимизация".
ii = [m.start() for m in re.finditer("ИИ-", full_text)]
bad_ii = [full_text[max(0, i - 30): i + 40].replace("\n", " ") for i in ii if "ИИ-оптимизац" not in full_text[max(0, i - 5): i + 20]]
check("all ИИ- occurrences refer to ИИ-оптимизация", not bad_ii, str(bad_ii))

out = ROOT / "evidence" / "report" / "gost-check.txt"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print("Wrote", out)
if any(line.startswith("FAIL") for line in lines):
    sys.exit(1)
