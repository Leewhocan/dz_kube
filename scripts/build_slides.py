#!/usr/bin/env python3
"""Build report/slides.pptx (13 slides, 16:9) with python-pptx."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "slides.pptx"
MON = ROOT / "evidence" / "monitoring"
FINAL = ROOT / "evidence" / "loadtest" / "final-k8s"

# Colours
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
TEAL = RGBColor(0x0E, 0x6B, 0x75)
ORANGE = RGBColor(0xD9, 0x6B, 0x1F)
LIGHT = RGBColor(0xEA, 0xF1, 0xF7)
PALE = RGBColor(0xF5, 0xF7, 0xFA)
GRAY = RGBColor(0x5B, 0x64, 0x70)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x14, 0x22, 0x33)
RED = RGBColor(0xC0, 0x39, 0x2B)
GREEN = RGBColor(0x1E, 0x7D, 0x4A)
FONT = "Calibri"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)


def set_bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def textbox(slide, x, y, w, h, text="", size=16, color=DARK, bold=False, align=PP_ALIGN.LEFT,
            font=FONT, italic=False, anchor=None, margins=(0.03, 0.03, 0.03, 0.03)):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(margins[0])
    tf.margin_right = Inches(margins[1])
    tf.margin_top = Inches(margins[2])
    tf.margin_bottom = Inches(margins[3])
    if anchor is not None:
        tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return tb


def add_paragraphs(tf, items, size=14, color=DARK, spacing=5, bullet_char="•  ", bold_lead=True):
    """items: list of str; a leading '**text**' part is rendered bold."""
    first = True
    for item in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(spacing)
        p.line_spacing = 1.02
        text = item
        bold_part = ""
        if text.startswith("**") and "**" in text[2:]:
            idx = text.find("**", 2)
            bold_part = text[2:idx]
            text = text[idx + 2:]
        if bullet_char:
            r = p.add_run(); r.text = bullet_char
            r.font.name = FONT; r.font.size = Pt(size); r.font.color.rgb = TEAL; r.font.bold = True
        if bold_part:
            r = p.add_run(); r.text = bold_part
            r.font.name = FONT; r.font.size = Pt(size); r.font.bold = True; r.font.color.rgb = color
        r = p.add_run(); r.text = text
        r.font.name = FONT; r.font.size = Pt(size); r.font.color.rgb = color
    return tf


def add_body(slide, items, x=0.62, y=1.42, w=12.1, h=5.3, size=17, color=DARK, spacing=8):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02); tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02); tf.margin_bottom = Inches(0.02)
    add_paragraphs(tf, items, size=size, color=color, spacing=spacing)
    return tb


def new_slide(title, n, kicker=None, dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    if dark:
        set_bg(slide, NAVY)
    else:
        set_bg(slide, WHITE)
        # accent bar left
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.0), Inches(0.0), Inches(0.13), Inches(7.5))
        bar.fill.solid(); bar.fill.fore_color.rgb = TEAL; bar.line.fill.background()
        if kicker:
            textbox(slide, 0.55, 0.32, 8.5, 0.25, kicker.upper(), 10, TEAL, True)
            textbox(slide, 0.55, 0.58, 12.2, 0.65, title, 27, NAVY, True)
        else:
            textbox(slide, 0.55, 0.36, 12.2, 0.7, title, 28, NAVY, True)
        # footer
        line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.55), Inches(7.1), Inches(12.75), Inches(7.1))
        line.line.color.rgb = RGBColor(0xD5, 0xDD, 0xE5); line.line.width = Pt(0.75)
        textbox(slide, 0.55, 7.14, 8.0, 0.25, "Высоконагруженный Go-сервис · учебный проект · 2026", 8.5, GRAY)
        textbox(slide, 11.9, 7.14, 0.85, 0.25, f"{n} / 13", 8.5, GRAY, align=PP_ALIGN.RIGHT)
    return slide


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def card(slide, x, y, w, h, title, body="", fill=LIGHT, title_color=NAVY, number=None, num_color=TEAL):
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.08
    sh.fill.solid(); sh.fill.fore_color.rgb = fill
    sh.line.color.rgb = RGBColor(0xD7, 0xE1, 0xEA); sh.line.width = Pt(0.75)
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.16); tf.margin_right = Inches(0.14)
    tf.margin_top = Inches(0.12); tf.margin_bottom = Inches(0.08)
    tf.vertical_anchor = 3  # middle
    p = tf.paragraphs[0]
    if number is not None:
        r = p.add_run(); r.text = number + "  "
        r.font.name = FONT; r.font.size = Pt(21); r.font.bold = True; r.font.color.rgb = num_color
    r = p.add_run(); r.text = title
    r.font.name = FONT; r.font.size = Pt(16); r.font.bold = True; r.font.color.rgb = title_color
    if body:
        p2 = tf.add_paragraph()
        p2.space_before = Pt(3)
        r = p2.add_run(); r.text = body
        r.font.name = FONT; r.font.size = Pt(12); r.font.color.rgb = GRAY
    return sh


def stat(slide, x, y, w, h, value, label, color=TEAL, fill=LIGHT, vsize=30, lsize=11):
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.08
    sh.fill.solid(); sh.fill.fore_color.rgb = fill
    sh.line.color.rgb = RGBColor(0xD7, 0xE1, 0xEA); sh.line.width = Pt(0.75)
    tf = sh.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.1); tf.margin_right = Inches(0.1); tf.margin_top = Inches(0.07); tf.margin_bottom = Inches(0.05)
    tf.vertical_anchor = 3
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = value
    r.font.name = FONT; r.font.size = Pt(vsize); r.font.bold = True; r.font.color.rgb = color
    p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER; p2.space_before = Pt(1)
    r = p2.add_run(); r.text = label
    r.font.name = FONT; r.font.size = Pt(lsize); r.font.color.rgb = GRAY
    return sh


def table(slide, headers, rows, x, y, w, h, col_widths_in, header_size=11, body_size=10.5, first_col_bold=False):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shape.table
    for i, cw in enumerate(col_widths_in):
        tbl.columns[i].width = Inches(cw)
    for j, text in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
        cell.margin_left = Inches(0.07); cell.margin_right = Inches(0.04)
        cell.margin_top = Inches(0.03); cell.margin_bottom = Inches(0.03)
        tf = cell.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]
        r = p.add_run(); r.text = text
        r.font.name = FONT; r.font.size = Pt(header_size); r.font.bold = True; r.font.color.rgb = WHITE
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            cell = tbl.cell(i + 1, j)
            cell.fill.solid(); cell.fill.fore_color.rgb = LIGHT if i % 2 == 0 else WHITE
            cell.margin_left = Inches(0.07); cell.margin_right = Inches(0.04)
            cell.margin_top = Inches(0.025); cell.margin_bottom = Inches(0.025)
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run(); r.text = str(text)
            r.font.name = FONT; r.font.size = Pt(body_size); r.font.color.rgb = DARK
            if j == 0 and first_col_bold:
                r.font.bold = True
    return tbl


def image(slide, filename, x, y, w, caption=""):
    slide.shapes.add_picture(str(MON / filename), Inches(x), Inches(y), width=Inches(w))
    if caption:
        textbox(slide, x, y + w * 0.38 + 0.03, w, 0.28, caption, 9, GRAY, italic=True, align=PP_ALIGN.CENTER)


def arrow(slide, x1, y1, x2, y2, color=TEAL, width=1.75):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    conn.line.color.rgb = color
    conn.line.width = Pt(width)
    ln = conn.line._get_or_add_ln()
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    return conn


# ===========================================================================
# Slide 1 - title
# ===========================================================================
s = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(s, NAVY)
# decorative shapes
circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.7), Inches(-1.2), Inches(4.5), Inches(4.5))
circ.fill.solid(); circ.fill.fore_color.rgb = RGBColor(0x17, 0x30, 0x50); circ.line.fill.background()
circ2 = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.7), Inches(4.9), Inches(3.2), Inches(3.2))
circ2.fill.solid(); circ2.fill.fore_color.rgb = RGBColor(0x16, 0x4A, 0x55); circ2.line.fill.background()
textbox(s, 0.7, 0.75, 8.0, 0.35, "УЧЕБНЫЙ ПРОЕКТ", 12, RGBColor(0x75, 0xD4, 0xD9), True)
textbox(s, 0.7, 1.35, 11.5, 2.2,
        "Высоконагруженный Go-сервис\nс онлайн-аналитикой аномалий", 37, WHITE, True)
textbox(s, 0.72, 3.35, 11.3, 0.5,
        "Go  ·  Kubernetes  ·  Redis  ·  Prometheus  ·  Grafana  ·  Alertmanager  ·  Locust", 16, RGBColor(0xBD, 0xD4, 0xE3))
# key results pills
pills = [("1 854,79", "RPS за 5 минут"), ("16 мс", "p95 end-to-end"), ("0", "ошибок из 556 410"), ("2 → 5", "реплик HPA")]
for i, (v, lab) in enumerate(pills):
    x = 0.72 + i * 3.03
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(4.4), Inches(2.72), Inches(1.25))
    sh.adjustments[0] = 0.12
    sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor(0x2A, 0x4C, 0x72); sh.line.color.rgb = RGBColor(0x3E, 0x6A, 0x8E)
    tf = sh.text_frame; tf.word_wrap = True; tf.vertical_anchor = 3
    tf.margin_left = Inches(0.1); tf.margin_right = Inches(0.1); tf.margin_top = Inches(0.05); tf.margin_bottom = Inches(0.05)
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = v; r.font.name = FONT; r.font.size = Pt(25); r.font.bold = True; r.font.color.rgb = RGBColor(0x7F, 0xE0, 0xD8)
    p = tf.add_paragraph(); p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = lab; r.font.name = FONT; r.font.size = Pt(10.5); r.font.color.rgb = RGBColor(0xC9, 0xDC, 0xEB)
textbox(s, 0.72, 6.45, 11.5, 0.35, "Никитос  ·  19 декабря 2026  ·  ~/hw-highload-go", 13, RGBColor(0xC9, 0xDC, 0xEB))
textbox(s, 0.72, 6.85, 11.5, 0.3, "Отчёт: report/report.docx  ·  презентация: report/slides.pptx  ·  доказательства: evidence/", 10.5, RGBColor(0x8F, 0xAB, 0xC0))
add_notes(s, "Цель проекта и ключевые результаты. Все цифры взяты из финального прогона 19.12.2026; доказательства — в каталоге evidence.")

# ===========================================================================
# Slide 2 - goal and criteria
# ===========================================================================
s = new_slide("Цель и критерии приёмки", 2, "Что требовалось")
add_body(s, [
    "**Сервис.** Go-приложение 200–300+ строк: ≥1000 RPS, rolling average (окно 50), z-score (2σ, окно 50), goroutines + channels.",
    "**Качество.** Точность прогноза >70% на синтетике, false positive rate <10%.",
    "**Kubernetes.** Deployment (2 реплики), Redis (Helm bitnami/redis), HPA CPU 70% min=2 max=5, Ingress NGINX для /metrics и /analyze.",
    "**Наблюдаемость.** Prometheus + Grafana (Helm), 2–3 дашборда (RPS, latency, anomaly_rate), Alertmanager: аномалий >5/мин.",
    "**Нагрузка.** ≥1000 RPS 5 минут, HPA до ≥4 реплик, latency <50 мс или документированные фактические значения.",
    "**Поставка.** Docker-образ <300 МБ, отчёт 5–10 страниц, презентация 8–15 слайдов, git-репозиторий с README, все доказательства в evidence/.",
], size=16.5, spacing=10)
# result strip
stats = [("1 854,79", "RPS", TEAL), ("16 мс", "p95", TEAL), ("7,68%", "FP", GREEN), ("20,6 МБ", "образ", TEAL), ("9", "страниц отчёта", NAVY)]
for i, (v, lab, c) in enumerate(stats):
    x = 0.62 + i * 2.48
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(5.75), Inches(2.28), Inches(0.95))
    sh.adjustments[0] = 0.12
    sh.fill.solid(); sh.fill.fore_color.rgb = LIGHT; sh.line.color.rgb = RGBColor(0xD7, 0xE1, 0xEA)
    tf = sh.text_frame; tf.vertical_anchor = 3
    tf.margin_left = Inches(0.05); tf.margin_right = Inches(0.05)
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = v; r.font.name = FONT; r.font.size = Pt(19); r.font.bold = True; r.font.color.rgb = c
    p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
    r = p2.add_run(); r.text = lab; r.font.name = FONT; r.font.size = Pt(9.5); r.font.color.rgb = GRAY
add_notes(s, "Все восемь критериев приёмки. Итоговые значения и ссылки на доказательства — в docs/acceptance-checklist.md.")

# ===========================================================================
# Slide 3 - architecture
# ===========================================================================
s = new_slide("Архитектура: поток телеметрии", 3, "Как это работает")
# Boxes
def box(x, y, w, h, title, sub="", fill=NAVY, tcolor=WHITE, ssize=10.5, tsize=14):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.1
    sh.fill.solid(); sh.fill.fore_color.rgb = fill
    sh.line.color.rgb = RGBColor(0xBC, 0xCC, 0xDA); sh.line.width = Pt(0.75)
    tf = sh.text_frame; tf.word_wrap = True; tf.vertical_anchor = 3
    tf.margin_left = Inches(0.08); tf.margin_right = Inches(0.08); tf.margin_top = Inches(0.04); tf.margin_bottom = Inches(0.04)
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = title; r.font.name = FONT; r.font.size = Pt(tsize); r.font.bold = True; r.font.color.rgb = tcolor
    if sub:
        p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER; p2.space_before = Pt(2)
        r = p2.add_run(); r.text = sub; r.font.name = FONT; r.font.size = Pt(ssize); r.font.color.rgb = RGBColor(0xC9, 0xDC, 0xEB)
    return sh

box(0.55, 1.75, 2.25, 1.15, "Locust", "master + 2 worker\n150 users, 5 мин")
box(3.35, 1.75, 2.35, 1.15, "NGINX Ingress", "/ingest · /analyze\n/metrics · /healthz", fill=TEAL)
box(6.25, 1.55, 3.15, 1.55, "go-service", "Service :80\nDeployment 2–5 pod'ов\nworker + channels", fill=NAVY)
box(10.15, 1.75, 2.5, 1.15, "Prometheus", "/metrics каждые 5 с\nправила алертов", fill=RGBColor(0x4B, 0x3F, 0x7A))
box(4.55, 3.95, 2.3, 1.05, "Redis", "bitnami/redis Helm\nкэш 50 событий", fill=RGBColor(0x9A, 0x3D, 0x2F), tsize=13)
box(7.45, 3.75, 2.3, 1.05, "Grafana", "3 дашборда\nPrometheus datasource", fill=RGBColor(0x3B, 0x5A, 0x44), tsize=13)
box(10.15, 3.95, 2.5, 1.05, "Alertmanager", "HighAnomalyRate\n> 5/мин, for 30 с", fill=RGBColor(0xB0, 0x3A, 0x2E), tsize=13)
# arrows: Locust -> Ingress -> go-service -> Prometheus, go-service -> Redis, Prometheus -> Alertmanager, Grafana -> Prometheus
arrow(s, 2.80, 2.32, 3.35, 2.32)
arrow(s, 5.70, 2.32, 6.25, 2.32)
arrow(s, 9.40, 2.15, 10.15, 2.15)
arrow(s, 7.05, 3.10, 5.75, 3.95)   # go-service -> Redis
arrow(s, 11.40, 2.90, 11.40, 3.95) # Prometheus -> Alertmanager
arrow(s, 9.75, 4.25, 10.15, 2.9, color=RGBColor(0x87, 0x99, 0xAA), width=1.25)  # Grafana -> Prometheus
# labels on arrows
textbox(s, 2.83, 1.95, 0.5, 0.25, "HTTP", 8.5, GRAY, italic=True)
textbox(s, 9.5, 1.72, 0.9, 0.25, "/metrics", 8.5, GRAY, italic=True)
textbox(s, 5.55, 3.35, 1.2, 0.25, "кэш (async)", 8.5, GRAY, italic=True)
textbox(s, 9.90, 3.35, 1.4, 0.25, "notify", 8.5, GRAY, italic=True)
# bottom callouts
add_body(s, [
    "**Hot path:** HTTP → канал (16 384) → воркер → кольцевой буфер 50 → z-score → ответ. Redis и логирование — вне критического пути.",
    "**Нагрузка:** HPA смотрит на CPU pod'ов go-service (70% от request); ingress, Prometheus и Grafana от HPA не зависят.",
], x=0.62, y=5.35, w=12.0, h=1.3, size=14.5, spacing=6)
add_notes(s, "Поток: Locust в кластере ходит через NGINX Ingress на Service go-service. Внутри pod'а — канал, воркер, кольцевой буфер. Redis-запись асинхронная. Prometheus скрейпит все pod'ы, Alertmanager получает алерт, Grafana показывает 3 дашборда.")

# ===========================================================================
# Slide 4 - Go service
# ===========================================================================
s = new_slide("Go-сервис: API, аналитика, конкурентность", 4, "Реализация")
card(s, 0.62, 1.35, 6.05, 2.35, "HTTP API",
     "POST /ingest  •  GET /analyze\nGET /metrics  •  GET /healthz, /readyz\n\nВалидация JSON, лимит 1 МБ, 400/415/503, backpressure\nRetry-After, JSON-ошибки, pprof :6060", fill=PALE)
card(s, 6.85, 1.35, 6.0, 2.35, "Аналитика",
     "Кольцевой буфер 50 значений RPS\nRolling average, one-step-ahead forecast\nz = (x − μ) / σ по предыдущему окну\n|z| > 2.0 → аномалия; прогрев 10 событий\nстатистика окна: p50, p95, min, max", fill=PALE)
card(s, 0.62, 3.9, 6.05, 2.35, "Конкурентность",
     "goroutine-воркер + канал 16 384 + reply-канал\ncache writer: батч 250 мс / до 512, Redis pipeline\nленточный логгер агрегатов раз в 10 с\ngraceful shutdown: HTTP → stopCh → Redis → close", fill=PALE)
card(s, 6.85, 3.9, 6.0, 2.35, "Надёжность и метрики",
     "redis_up, redis_errors_total, cache_dropped_total\nhttp_requests_total, request_duration_seconds\nanomalies_total, anomaly_rate, current_rps, rolling_avg\ndegraded-режим без Redis; non-root distroless; read-only rootfs", fill=PALE)
textbox(s, 0.62, 6.42, 12.2, 0.45, "1 714 строк Go-кода (без тестов)  ·  413 строк тестов  ·  go vet / go test — PASS  ·  gofmt clean", 13, TEAL, True)
add_notes(s, "Ключевые решения: отдельный воркер и буферизованный канал; z-score по предыдущему окну, чтобы выброс не маскировал сам себя; Redis-запись асинхронная и батчевая, отказ Redis не ломает ingest; pprof вынесен на порт 6060.")

# ===========================================================================
# Slide 5 - model quality
# ===========================================================================
s = new_slide("Качество модели: точность и ложные срабатывания", 5, "Синтетика и тесты")
stat(s, 0.62, 1.35, 3.0, 1.55, "98,28%", "forecast accuracy (1 − MAPE)", TEAL, LIGHT, 32)
stat(s, 3.85, 1.35, 3.0, 1.55, "7,68%", "false positive rate", GREEN, LIGHT, 32)
stat(s, 7.08, 1.35, 2.85, 1.55, "100%", "recall на инъекциях", TEAL, LIGHT, 32)
stat(s, 10.16, 1.35, 2.55, 1.55, "4 950", "оценённых точек", NAVY, LIGHT, 30)
add_body(s, [
    "**Ряд:** 5000 точек, база 1000 RPS, медленная синусоида ±45, быстрая ±8, гауссов шум σ=18; без инъекций для FP, отдельный тест — 19 spike/drop.",
    "**Метрики:** accuracy = 100%·(1−MAPE); within10 = 100%; MAPE = 1,72%; FP = 380/4950; recall = 19/19.",
    "**Тесты:** кольцевой буфер, z-score, нулевое σ, детерминизм, API-валидация, timestamp-форматы, health/metrics — всё зелёное.",
], x=0.62, y=3.25, w=12.1, h=2.0, size=16.5, spacing=9)
# quality bar
textbox(s, 0.62, 5.5, 12.0, 0.35, "Требования: accuracy > 70%  ·  FP < 10%  →  выполнены с запасом; FP не нулевой — цена порога 2σ на шуме", 14, NAVY, True)
bar = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.62), Inches(5.98), Inches(12.0), Inches(0.42))
bar.fill.solid(); bar.fill.fore_color.rgb = RGBColor(0xE3, 0xE8, 0xEE); bar.line.fill.background()
teal = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.62), Inches(5.98), Inches(11.8), Inches(0.42))
teal.fill.solid(); teal.fill.fore_color.rgb = TEAL; teal.line.fill.background()
textbox(s, 0.75, 6.02, 11.7, 0.3, "accuracy 98,28%  (порог 70%)   •   FP 7,68%  (порог 10%)", 12.5, WHITE, True)
add_notes(s, "Accuracy 98,28% при пороге 70% и FP 7,68% при пороге 10%. FP не ноль: при пороге 2σ на гауссовом шуме ожидается около 4,6%; добавка — конечное окно и сезонная составляющая. В продакшене порог настраивается под стоимость ошибок.")

# ===========================================================================
# Slide 6 - container
# ===========================================================================
s = new_slide("Контейнеризация: 20,6 МБ и graceful shutdown", 6, "Docker")
# size bar visual
textbox(s, 0.62, 1.45, 4.0, 0.5, "20,6 МБ", 46, TEAL, True)
textbox(s, 4.0, 1.58, 4.0, 0.5, "из 300 МБ допустимых", 16, GRAY)
base = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.62), Inches(2.2), Inches(11.9), Inches(0.38))
base.fill.solid(); base.fill.fore_color.rgb = RGBColor(0xE3, 0xE8, 0xEE); base.line.fill.background()
used = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.62), Inches(2.2), Inches(11.9 * 20.6 / 300), Inches(0.38))
used.fill.solid(); used.fill.fore_color.rgb = TEAL; used.line.fill.background()
textbox(s, 0.62, 2.68, 11.9, 0.3, "1 / 15 шкалы: distroless static + статический бинарник, без shell и libc", 11.5, GRAY, italic=True)
add_body(s, [
    "**Multi-stage:** golang:1.25-alpine (CGO_ENABLED=0, -trimpath -s -w) → gcr.io/distroless/static-debian12:nonroot.",
    "**Безопасность:** UID 65532, read-only rootfs, allowPrivilegeEscalation=false, capabilities drop ALL.",
    "**Smoke:** 30 baseline + spike → anomaly=true, z≈244,8, Redis LLEN=31, TTL≈3600 с, /healthz=ok, cache.healthy=true.",
    "**SIGTERM:** в логе «shutdown signal received» → «service stopped»; отдельно проверен degraded-режим без Redis.",
    "**Сборка:** docker images — go-service:local 20,6 МБ; в K3s импортирован в containerd без registry.",
], x=0.62, y=3.15, w=12.1, h=3.3, size=16, spacing=10)
add_notes(s, "Многоступенчатая сборка, distroless nonroot, 20,6 МБ по docker images. Локальный compose smoke с Redis подтвердил кэш и graceful shutdown; отдельный прогон без Redis подтвердил degraded-режим.")

# ===========================================================================
# Slide 7 - Kubernetes
# ===========================================================================
s = new_slide("Kubernetes: состав стенда и манифесты", 7, "Развёртывание")
card(s, 0.62, 1.35, 5.9, 2.4, "Кластер",
     "K3s v1.37.4+k3s1 в Docker-контейнере (1 node)\nAPI 127.0.0.1:6443, Ingress localhost:8080→30080\nKind/Minikube заблокированы песочницей DSH;\nKind-конфиг и Makefile приложены для обычной машины", fill=PALE)
card(s, 6.75, 1.35, 6.1, 2.4, "Приложение",
     "Deployment go-service: 2 реплики → HPA 2..5\nService :80, PDB minAvailable=1, probes /healthz\nIngress: /ingest, /analyze, /metrics, /healthz, /readyz\nrequests 20m/64Mi, limits 500m/256Mi; GOMEMLIMIT=180MiB", fill=PALE)
table(s,
      ["Компонент", "Поставка / версия", "Роль"],
      [
          ["Redis", "bitnami/redis 28.3.20, Helm", "кэш 50 событий, TTL 1 ч, auth из Secret"],
          ["Ingress", "ingress-nginx 4.15.1, Helm", "NodePort 30080 → host 8080"],
          ["metrics-server", "3.14.0, Helm", "CPU для HPA; --kubelet-insecure-tls"],
          ["Prometheus", "prometheus-community 31.3.1", "scrape go-service 5 с; правило HighAnomalyRate"],
          ["Grafana", "grafana/grafana 10.5.15", "3 дашборда + datasource через ConfigMap"],
      ],
      x=0.62, y=3.95, w=12.2, h=2.45, col_widths_in=[1.7, 4.1, 6.4], header_size=11, body_size=11, first_col_bold=True)
textbox(s, 0.62, 6.55, 12.2, 0.35, "kubeconform: 13 ресурсов из 7 YAML — все Valid  ·  Helm-шаблоны рендерятся без ошибок  ·  образ импортирован в containerd", 11.5, GRAY, italic=True)
add_notes(s, "Фактический кластер — K3s в Docker из-за блокировки вложенного docker в песочнице. Это полноценный Kubernetes; Deployment, HPA, Ingress, Redis, Prometheus и Grafana развёрнуты одинаковыми манифестами и Helm-values, что и для Kind.")

# ===========================================================================
# Slide 8 - HPA
# ===========================================================================
s = new_slide("HPA: 2 → 4 → 5 pod'ов за 48 секунд", 8, "Автомасштабирование")
# chart from monitor CSV
monitor_csv = FINAL / "hpa-monitor.csv"
rows = []
with open(monitor_csv, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        if r.get("timestamp") and r.get("ready_go_pods") not in ("", None):
            rows.append(r)
start_dt = dt.datetime.fromisoformat(rows[0]["timestamp"])
end_dt = dt.datetime.fromisoformat(rows[-1]["timestamp"])
# sample every 30s
samples = []
tcur = start_dt.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
while tcur <= end_dt:
    best = min(rows, key=lambda r: abs((dt.datetime.fromisoformat(r["timestamp"]) - tcur).total_seconds()))
    samples.append((tcur, best))
    tcur += dt.timedelta(seconds=30)
cd = CategoryChartData()
cd.categories = [t.strftime("%H:%M:%S") for t, _ in samples]
cd.add_series("Готовых pod'ов", [int(float(r["ready_go_pods"])) for _, r in samples])
cd.add_series("HPA desired", [int(float(r["hpa_desired_replicas"])) for _, r in samples])
chart_shape = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.55), Inches(1.35), Inches(7.5), Inches(4.4), cd)
chart = chart_shape.chart
chart.has_title = False
chart.font.name = FONT
chart.font.size = Pt(10)
chart.has_legend = True
chart.legend.position = XL_LEGEND_POSITION.BOTTOM
chart.legend.include_in_layout = False
try:
    chart.category_axis.tick_label_skip = 2
    chart.category_axis.tick_labels.font.size = Pt(9)
    chart.value_axis.minimum_scale = 0
    chart.value_axis.maximum_scale = 6
    chart.value_axis.major_unit = 1
    chart.value_axis.tick_labels.font.size = Pt(10)
    chart.value_axis.has_major_gridlines = True
except Exception:
    pass
chart.series[0].format.line.color.rgb = TEAL
chart.series[1].format.line.color.rgb = ORANGE
# table of milestones on right
table(s,
      ["Время", "Pod'ы", "CPU % / 70%"],
      [
          ["16:52:16", "2", "7%"],
          ["16:52:36", "4", "142%"],
          ["16:53:06", "5", "513%"],
          ["16:53–16:57", "5", "396–492%"],
      ],
      x=8.3, y=1.45, w=4.45, h=2.15, col_widths_in=[1.25, 0.9, 2.3], header_size=10.5, body_size=11, first_col_bold=False)
textbox(s, 8.3, 3.75, 4.45, 1.6, "2 → 4: +18 с\n2 → 5: +48 с\nпик: 5 pod'ов\nHPA у maxReplicas=5", 16, NAVY, True)
textbox(s, 8.3, 5.15, 4.45, 1.25, "CPU — % от request 20m.\nНа 5 pod'ах суммарно ~0,9–1,0 cores.", 11.5, GRAY)
textbox(s, 0.62, 5.95, 7.3, 0.5, "HPA: CPU 70%, min 2, max 5; scaleUp 100%/30 с или +2 pod/30 с; scaleDown stabilization 300 с", 11, GRAY, italic=True)
add_notes(s, "График по hpa-monitor.csv (каждые 5 с). После старта нагрузки HPA добавил 2 pod'а к 16:52:36 и вышел на 5 к 16:53:06. CPU показан как процент от request 20m; на 5 pod'ах HPA упёрся в max=5. В проде request нужно поднять.")

# ===========================================================================
# Slide 9 - monitoring
# ===========================================================================
s = new_slide("Мониторинг: Prometheus, Grafana, Alertmanager", 9, "Наблюдаемость")
add_body(s, [
    "**Prometheus 3.17.0:** 2 → 5 go-service-таргетов, все UP; scrape 5 с; правило HighAnomalyRate (health=ok).",
    "**Grafana 12.3.1:** 3 провижиненных дашборда (RPS & Replicas, Latency, Anomalies & Alerts), по 8 панелей; datasource Prometheus.",
    "**Алерт:** sum(rate(anomalies_total[1m])) * 60 > 5, for 30 с → firing; Alertmanager получил active-алерт (startsAt 13:52:51 UTC).",
], x=0.62, y=1.35, w=12.1, h=1.7, size=14.5, spacing=6)
image(s, "grafana-rps-final.png", 0.62, 2.85, 8.6, "Рис. 1. Highload Go - RPS & Replicas: 5 pod'ов, ~1,88 тыс. req/s, 0 ошибок 5xx")
# right column stat
stat(s, 9.55, 2.95, 3.3, 1.15, "3", "dashboard'а", TEAL, LIGHT, 30, 11)
stat(s, 9.55, 4.25, 3.3, 1.15, "UP", "все go-service таргеты", GREEN, LIGHT, 28, 11)
stat(s, 9.55, 5.55, 3.3, 1.0, "FIRING", "HighAnomalyRate", RED, RGBColor(0xFB, 0xEA, 0xE8), 24, 10)
add_notes(s, "Prometheus собирает метрики со всех pod'ов; к финалу — 5 таргетов. Grafana показывает три дашборда; правило HighAnomalyRate загружено и сработало в ходе теста. Скриншот — за период 16:52:30–16:57:00.")

# ===========================================================================
# Slide 10 - load test
# ===========================================================================
s = new_slide("Нагрузочный тест: 5 минут, 1 855 RPS", 10, "Эксперимент")
stat(s, 0.62, 1.35, 2.95, 1.2, "556 410", "запросов за 5 мин", TEAL, LIGHT, 27)
stat(s, 3.75, 1.35, 2.95, 1.2, "1 854,79", "RPS (Locust)", TEAL, LIGHT, 27)
stat(s, 6.88, 1.35, 2.75, 1.2, "16 мс", "p95 end-to-end", TEAL, LIGHT, 27)
stat(s, 9.81, 1.35, 2.9, 1.2, "0", "ошибок", GREEN, LIGHT, 27)
table(s,
      ["Прогон", "Где Locust", "RPS", "p95"],
      [
          ["calibrate", "хост, 1 процесс", "1 420,19", "110 мс"],
          ["distributed-before", "хост, 2 worker", "862,09", "240 мс"],
          ["final-k8s", "в кластере, 2 worker", "1 854,79", "16 мс"],
      ],
      x=0.62, y=2.85, w=5.85, h=1.55, col_widths_in=[1.85, 2.0, 1.05, 0.95], header_size=10, body_size=10.5)
add_body(s, [
    "**Методика:** Locust master + 2 worker pod'а; 150 users, spawn 20/с; 90% POST /ingest, 10% GET /analyze; 2% spike-инъекций.",
    "**Цель:** ClusterIP NGINX Ingress (полный путь через ingress).",
    "**Метрики:** median 10 мс, p95 16 мс, p99 21 мс; серверный p95 0,95 мс; аномалии ~1 840/мин.",
], x=6.75, y=2.78, w=5.9, h=2.0, size=13.5, spacing=5)
image(s, "grafana-latency-final.png", 0.62, 4.25, 6.3, "Рис. 2. Latency: серверный p95 0,950 мс, p99 0,990 мс")
add_body(s, [
    "**Почему не хост:** 110–290 мс были артефактом Docker Desktop port-mapping и CPU локального Locust; серверный p95 <1 мс.",
    "**После переноса в кластер:** 1 854,79 RPS, p95 16 мс, p99 21 мс, 0 ошибок.",
], x=7.15, y=4.35, w=5.55, h=1.9, size=12.5, spacing=5)
add_notes(s, "Финальный тест: 556 410 запросов, 0 ошибок, 1854,79 RPS, p95 16 мс, p99 21 мс. Сравнение с локальными прогонами показывает, что узким местом был стенд, а не сервис. Серверная latency — 0,95 мс p95.")

# ===========================================================================
# Slide 11 - anomalies & alerting
# ===========================================================================
s = new_slide("Аномалии и алертинг: от инъекции до Alertmanager", 11, "Замкнутый контур")
image(s, "grafana-anomalies-final.png", 0.62, 1.3, 8.5, "Рис. 3. Anomalies & Alerts: ~2 тыс. аномалий/мин; HighAnomalyRate FIRING")
add_body(s, [
    "**Инъекция:** 2% ingest-событий — spike ×2,2–3,2; детектор дополнительно фиксирует drop-события после spike.",
    "**Порог:** > 5 аномалий/мин (rate за 1 мин), for 30 с; в тесте — ~1 840/мин.",
    "**Результат:** Prometheus ALERTS = firing; Alertmanager active, startsAt 13:52:51 UTC.",
    "**Воспроизводимость:** правило и дашборд в git; скриншот и JSON — в evidence/monitoring/.",
], x=9.35, y=1.45, w=3.45, h=4.1, size=13, spacing=7)
stat(s, 9.35, 5.35, 3.35, 1.15, "~1 840 / мин", "аномалий в финальном тесте", RED, RGBColor(0xFB, 0xEA, 0xE8), 23, 10)
add_notes(s, "Инжектированные 2% spike-событий нужны, чтобы проверить детектор и алерт. В финальном окне средняя частота — около 1840 аномалий/мин, правило HighAnomalyRate в состоянии firing, Alertmanager получил алерт.")

# ===========================================================================
# Slide 12 - difficulties
# ===========================================================================
s = new_slide("Трудности и решения", 12, "Что пошло не по плану")
table(s,
      ["Проблема", "Решение"],
      [
          ["Kind и Minikube не запускаются под DSH: вложенный docker → permission denied", "K3s v1.37.4 в Docker-контейнере; API 6443 и NodePort 30080 проброшены; Kind-конфиг и Makefile — для обычной машины"],
          ["Локальный Locust через Docker Desktop: p95 110–290 мс", "Перенесли генератор в кластер (master + 2 worker) → p95 16 мс; серверный p95 <1 мс"],
          ["kubectl cp на Windows не принимает абсолютный путь C:\\...", "Относительные пути + results sidecar (busybox) в run-loadtest-k8s.ps1"],
          ["Первый pod-smoke: 32 sample вместо 31", "До этого ingress-smoke отправил 1 POST в тот же pod; pod'ы перезапущены, smoke повторён; попытка сохранена"],
          ["HPA: <unknown>/70% в первые секунды", "Нормальный прогрев metrics-server; затем ScalingActive/ValidMetricFound; HPA 2→4→5"],
          ["Redis bitnami:latest, dev-секреты, без TLS/PV", "Задокументировано как lab-ограничение; для прода — digest, Sealed Secrets, TLS, persistence, закрыть /metrics"],
      ],
      x=0.62, y=1.35, w=12.2, h=4.55, col_widths_in=[5.3, 6.9], header_size=11.5, body_size=10.5, first_col_bold=False)
add_notes(s, "Главная трудность — блокировка вложенного docker в песочнице. Kind и Minikube не смогли запуститься, поэтому использован K3s в Docker. Это отражено в docs/platform-decision.md и в отчёте; для обычной машины Kind-путь описан в README.")

# ===========================================================================
# Slide 13 - conclusions
# ===========================================================================
s = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(s, NAVY)
circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.2), Inches(4.2), Inches(4.6), Inches(4.6))
circ.fill.solid(); circ.fill.fore_color.rgb = RGBColor(0x17, 0x30, 0x50); circ.line.fill.background()
textbox(s, 0.7, 0.6, 11.6, 0.35, "ВЫВОДЫ", 12, RGBColor(0x75, 0xD4, 0xD9), True)
textbox(s, 0.7, 1.05, 11.8, 1.0, "Проект выполнен и проверен под нагрузкой", 32, WHITE, True)
items = [
    "1 854,79 RPS, 0 ошибок, p95 16 мс, p99 21 мс на 5-минутном тесте; HPA 2→5, алерт HighAnomalyRate сработал.",
    "Accuracy 98,28%, FP 7,68%, recall 100%; 1 714 строк кода и 413 строк тестов; go vet/test — PASS.",
    "Docker-образ 20,6 МБ (distroless, non-root, read-only); Redis-кэш и graceful degradation подтверждены.",
    "Prometheus + Grafana + Alertmanager: 3 дашборда, 5 scrape-таргетов, правило и алерт проверены.",
    "Главный инженерный вывод: latency нужно разделять на серверную и end-to-end; узкое место локальных прогонов было в стенде.",
]
tb = s.shapes.add_textbox(Inches(0.7), Inches(2.05), Inches(11.6), Inches(2.8))
tf = tb.text_frame; tf.word_wrap = True
for i, it in enumerate(items):
    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
    p.space_after = Pt(7)
    r = p.add_run(); r.text = it; r.font.name = FONT; r.font.size = Pt(14); r.font.color.rgb = RGBColor(0xD8, 0xE5, 0xF0)
# repo card
sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(5.2), Inches(7.5), Inches(1.45))
sh.adjustments[0] = 0.08; sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor(0x2A, 0x4C, 0x72); sh.line.color.rgb = RGBColor(0x3E, 0x6A, 0x8E)
tf = sh.text_frame; tf.word_wrap = True; tf.margin_left = Inches(0.18); tf.margin_top = Inches(0.1)
p = tf.paragraphs[0]
r = p.add_run(); r.text = "~/hw-highload-go"; r.font.name = "Consolas"; r.font.size = Pt(17); r.font.bold = True; r.font.color.rgb = WHITE
p = tf.add_paragraph(); p.space_before = Pt(4)
r = p.add_run(); r.text = "README.md · report/report.docx · report/report.pdf · report/slides.pptx · evidence/ · docs/"; r.font.name = FONT; r.font.size = Pt(10.5); r.font.color.rgb = RGBColor(0xBD, 0xD4, 0xE3)
# right side mini list
textbox(s, 8.55, 5.2, 4.0, 0.3, "СМ. ТАКЖЕ", 10.5, RGBColor(0x75, 0xD4, 0xD9), True)
textbox(s, 8.55, 5.55, 4.0, 1.2, "docs/acceptance-checklist.md\ndocs/loadtest.md\ndocs/platform-decision.md\nevidence/README.md", 11.5, RGBColor(0xC9, 0xDC, 0xEB))
textbox(s, 0.7, 6.95, 11.8, 0.35, "Спасибо за внимание  ·  вопросы?", 13, RGBColor(0x8F, 0xAB, 0xC0))
add_notes(s, "Итог: критерии выполнены. Отдельно подчеркнуть разделение server-side и end-to-end latency и осознанный выбор K3s из-за ограничений песочницы; Kind-путь приложен для обычной машины.")

prs.save(OUT)
print("Wrote", OUT, "slides:", len(prs.slides))
