#!/usr/bin/env python3
"""Read report/report.pdf and refresh report/toc-pages.json and report/meta.json."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "reportdeps"))
from pypdf import PdfReader  # type: ignore

PDF = ROOT / "report" / "report.pdf"
ENTRIES = ROOT / "report" / "toc-entries.json"
TOC_OUT = ROOT / "report" / "toc-pages.json"
META_OUT = ROOT / "report" / "meta.json"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


reader = PdfReader(str(PDF))
pages = [norm(page.extract_text() or "") for page in reader.pages]
entries = json.loads(ENTRIES.read_text(encoding="utf-8"))
mapping = {}
missing = []
for title in entries:
    needle = norm(title)
    page_no = None
    # Pages 1-3 are title, abstract and contents; search from page 4.
    for idx in range(3, len(pages)):
        if needle in pages[idx]:
            page_no = idx + 1
            break
    if page_no is None:
        missing.append(title)
    else:
        mapping[title] = page_no

TOC_OUT.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
META_OUT.write_text(json.dumps({"pages": len(pages)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("PDF pages:", len(pages))
print(json.dumps(mapping, ensure_ascii=False, indent=2))
if missing:
    print("MISSING:", json.dumps(missing, ensure_ascii=False))
    sys.exit(2)
