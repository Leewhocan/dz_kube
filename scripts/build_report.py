#!/usr/bin/env python3
"""Build report/report.docx (GOST 7.32-2017 style) and report/report.md.

The static table of contents uses page numbers from report/toc-pages.json if it
exists. After converting the DOCX to PDF, scripts/update_report_meta.py reads the
PDF and refreshes toc-pages.json + meta.json; running this script again makes the
DOCX/PDF page numbers consistent.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "report"
ASSETS = REPORT_DIR / "assets"
MON = ROOT / "evidence" / "monitoring"
DOCX_PATH = REPORT_DIR / "report.docx"
MD_PATH = REPORT_DIR / "report.md"
TOC_MAP_PATH = REPORT_DIR / "toc-pages.json"
META_PATH = REPORT_DIR / "meta.json"
TOC_ENTRIES_PATH = REPORT_DIR / "toc-entries.json"

toc_map = json.loads(TOC_MAP_PATH.read_text(encoding="utf-8")) if TOC_MAP_PATH.exists() else {}
meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {"pages": 00}
PAGES = meta.get("pages", "00")

TOTAL_TABLES = 5
TOTAL_FIGURES = 3
TOTAL_SOURCES = 12
TOTAL_APPENDICES = 1

# Table of contents entries. The same strings are used for the headings.
TOC = [
    ("struct", "ВВЕДЕНИЕ"),
    ("section", "1 Архитектура и реализация сервиса"),
    ("subsection", "1.1 Архитектура и поток данных"),
    ("subsection", "1.2 Реализация Go-сервиса"),
    ("subsection", "1.3 Оценка качества аналитической модели"),
    ("section", "2 Контейнеризация, развертывание и мониторинг"),
    ("subsection", "2.1 Контейнеризация"),
    ("subsection", "2.2 Развертывание в Kubernetes"),
    ("subsection", "2.3 Мониторинг и оповещение"),
    ("section", "3 Нагрузочное тестирование и анализ результатов"),
    ("subsection", "3.1 Методика испытаний"),
    ("subsection", "3.2 Результаты нагрузочного тестирования"),
    ("subsection", "3.3 Анализ результатов и трудности"),
    ("struct", "ЗАКЛЮЧЕНИЕ"),
    ("struct", "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ"),
    ("struct", "ПРИЛОЖЕНИЕ А"),
]
TOC_ENTRIES_PATH.write_text(json.dumps([t for _, t in TOC], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

md: list[str] = []

doc = Document()
section = doc.sections[0]
section.page_width = Cm(21.0)
section.page_height = Cm(29.7)
section.left_margin = Cm(3.0)
section.right_margin = Cm(1.5)
section.top_margin = Cm(2.0)
section.bottom_margin = Cm(2.0)
section.header_distance = Cm(1.0)
section.footer_distance = Cm(1.0)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
normal.paragraph_format.line_spacing = 1.5
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(0)
normal.paragraph_format.first_line_indent = Cm(1.25)
normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

doc.core_properties.title = "Разработка и развертывание высоконагруженного сервиса с ИИ-оптимизацией на Go в Kubernetes"
doc.core_properties.author = "Никитос"
doc.core_properties.subject = "Отчет о выполнении учебного проекта"
doc.core_properties.language = "ru-RU"


def set_run(run, size=None, bold=None):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    return run


def add_footer_page_field(footer):
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "Times New Roman")
    rPr.append(rFonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "24")
    rPr.append(sz)
    r.append(rPr)
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    p._p.append(fld)


section.different_first_page_header_footer = True
add_footer_page_field(section.footer)


def body(text):
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(text)
    set_run(r)
    md.append(text + "\n")
    return p


def structural(title, page_break=True):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.keep_with_next = True
    if page_break:
        p.paragraph_format.page_break_before = True
    r = p.add_run(title.upper())
    set_run(r, 14, True)
    md.append(f"## {title.upper()}\n")
    return p


def section_heading(title):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.page_break_before = True
    r = p.add_run(title)
    set_run(r, 14, True)
    md.append(f"## {title}\n")
    return p


def subsection_heading(title):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run(r, 12, True)
    md.append(f"### {title}\n")
    return p


def table_caption(caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(caption)
    set_run(r, 12)
    md.append(f"**{caption}**\n")


def add_table(caption, headers, rows, widths_cm, font_size=10.5):
    table_caption(caption)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(str(h))
        set_run(r, font_size)
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F2F2F2")
        tcPr.append(shd)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cell = cells[i]
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(str(value))
            set_run(r, font_size)
    for row in t.rows:
        for i, width in enumerate(widths_cm):
            row.cells[i].width = Cm(width)
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
    headerTrPr = t.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    headerTrPr.append(tblHeader)
    # Spacer after the table.
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    md.append("| " + " | ".join(headers) + " |")
    md.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        md.append("| " + " | ".join(str(v) for v in row) + " |")
    md.append("")


def figure(path, caption, width_cm=16.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run()
    r.add_picture(str(path), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.first_line_indent = Cm(0)
    cap.paragraph_format.line_spacing = 1.0
    cap.paragraph_format.space_before = Pt(0)
    cap.paragraph_format.space_after = Pt(8)
    cr = cap.add_run(caption)
    set_run(cr, 12)
    try:
        rel = path.relative_to(REPORT_DIR).as_posix()
    except ValueError:
        try:
            rel = "../" + path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = path.as_posix()
    md.append(f"![{caption}]({rel})\n")


def toc_entry(kind, title):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    if kind == "subsection":
        p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(16.3), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    page = toc_map.get(title, "00")
    r = p.add_run(title)
    set_run(r, 12)
    r = p.add_run("\t" + str(page))
    set_run(r, 12)
    if kind == "subsection":
        md.append("  - " + title + " — " + str(page))
    else:
        md.append("- " + title + " — " + str(page))


def title_page():
    # GOST 7.32-2017 title page; replace the placeholders with the actual
    # organisation, group, supervisor and city.
    def c(text, size=12, bold=False, before=0, after=0, italic=False):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        r = p.add_run(text)
        set_run(r, size, bold)
        r.italic = italic
        return p

    c("МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ", 12)
    c("РОССИЙСКОЙ ФЕДЕРАЦИИ", 12)
    c("____________________________________________________________", 12, before=4)
    c("(наименование образовательной организации)", 10)
    c("Кафедра _________________________________________________", 12, before=10)
    c("", 12, before=55)
    c("ОТЧЁТ", 18, True)
    c("о выполнении учебного проекта", 14)
    c("«Разработка и развертывание высоконагруженного сервиса", 14, True, before=18)
    c("с ИИ-оптимизацией на Go в Kubernetes»", 14, True)
    c("", 12, before=55)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(3.0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run("Выполнил: студент группы ____________  / Никитос /")
    set_run(r, 12)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(3.0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run("Руководитель: ______________________  / ______________ /")
    set_run(r, 12)
    c("", 12, before=70)
    c("________________, 2026", 12)


# ---------------------------------------------------------------------------
# Title page
# ---------------------------------------------------------------------------
title_page()

# ---------------------------------------------------------------------------
# Abstract
# ---------------------------------------------------------------------------
structural("РЕФЕРАТ", page_break=True)
body(f"Отчёт: {PAGES} с., {TOTAL_TABLES} табл., {TOTAL_FIGURES} рис., {TOTAL_SOURCES} источников, {TOTAL_APPENDICES} приложение.")
body("Ключевые слова: Go, Kubernetes, HPA, NGINX Ingress, Redis, Prometheus, Grafana, Alertmanager, Locust, rolling average, z-score, обнаружение аномалий, нагрузочное тестирование.")
body("Объект разработки — высоконагруженный сервис приёма телеметрии, выполняющий онлайн-анализ потока событий. Цель работы — реализовать сервис на языке Go, развернуть его в Kubernetes и подтвердить работоспособность при нагрузке не менее 1000 запросов в секунду.")
body("В работе реализованы: HTTP-интерфейс приёма и анализа телеметрии, кольцевой буфер на 50 событий, скользящее среднее, детектор аномалий на основе z-оценки с порогом 2σ, асинхронный воркер с каналом, Redis-кэш с деградацией при отказе, метрики Prometheus. Подготовлены Docker-образ, манифесты Kubernetes, Helm-values, дашборды Grafana и правило Alertmanager. Проведено пятиминутное нагрузочное тестирование через NGINX Ingress с 150 пользователями Locust. Получены 1 854,79 запроса в секунду, p95 16 мс и 0 ошибок; HPA масштабировал Deployment с 2 до 5 pod'ов; правило HighAnomalyRate перешло в состояние firing. Точность прогноза на синтетических данных составила 98,28 %, доля ложных срабатываний — 7,68 %.")

# ---------------------------------------------------------------------------
# Contents
# ---------------------------------------------------------------------------
structural("СОДЕРЖАНИЕ", page_break=True)
for kind, title in TOC:
    toc_entry(kind, title)

# ---------------------------------------------------------------------------
# Introduction
# ---------------------------------------------------------------------------
structural("ВВЕДЕНИЕ", page_break=True)
body("Современные распределённые системы требуют непрерывного наблюдения за нагрузкой и своевременного выявления отклонений в работе. Рост числа запросов, неравномерность трафика и отказы отдельных компонентов приводят к деградации качества обслуживания, поэтому сервис должен не только обрабатывать поток телеметрии, но и обнаруживать аномалии в реальном времени, предоставлять метрики и масштабироваться автоматически.")
body("Цель работы — разработать и развернуть высоконагруженный Go-сервис с онлайн-аналитикой аномалий и проверить его работоспособность при нагрузке не менее 1000 запросов в секунду. Для достижения цели решались задачи: реализовать HTTP API приёма и анализа событий; обеспечить кольцевой буфер на 50 событий, скользящее среднее и z-оценку с порогом 2σ; применить горутины и каналы для асинхронной обработки; подключить Redis-кэш с сохранением работоспособности при его недоступности; экспортировать метрики Prometheus; собрать компактный Docker-образ; подготовить манифесты Kubernetes, HPA, Ingress, Prometheus, Grafana и Alertmanager; выполнить нагрузочное тестирование и оценить достигнутые показатели.")
body("В качестве ИИ-оптимизации в работе применена онлайн-статистическая модель: скользящее среднее используется как прогноз следующего значения, а z-оценка — как детектор аномалий. Модель не требует предварительного обучения, работает в потоковом режиме и допускает интерпретацию каждого решения. Оформление отчёта выполнено с учётом требований ГОСТ 7.32-2017 [1].")

# ---------------------------------------------------------------------------
# Section 1
# ---------------------------------------------------------------------------
section_heading("1 Архитектура и реализация сервиса")
subsection_heading("1.1 Архитектура и поток данных")
body("Сервис построен по схеме «HTTP-обработчик — буферизованный канал — воркер — аналитика — асинхронный кэш». Функциональная схема приведена на рисунке 1. Клиент отправляет телеметрию через NGINX Ingress; запросы распределяются между pod'ами Deployment go-service. Внутри каждого pod'а обработчик помещает событие в канал, воркер обновляет кольцевой буфер и метрики, а запись в Redis выполняется отдельной горутиной.")
figure(ASSETS / "architecture.png", "Рисунок 1 – Схема взаимодействия компонентов", 15.0)
body("Обработка события включает проверку JSON, расчёт z-оценки по предыдущему окну из 50 наблюдений и добавление значения в кольцевой буфер. Rolling average и прогноз следующего значения вычисляются по окну, включающему новое событие. При недоступности Redis сервис продолжает принимать телеметрию в памяти, а состояние здоровья переходит в degraded; это обеспечивает устойчивость к отказам кэша.")
subsection_heading("1.2 Реализация Go-сервиса")
body("Сервис реализован на стандартной библиотеке net/http с маршрутизацией по шаблонам Go 1.22+ [2]. Предусмотрены эндпоинты POST /ingest, GET /analyze, GET /metrics, GET /healthz и GET /readyz. Входные данные проверяются на обязательность полей, допустимые диапазоны, отсутствие неизвестных полей и корректность временной метки; тело запроса ограничено 1 МБ. При переполнении очереди возвращается код 503 с заголовком Retry-After, что реализует обратное давление вместо неограниченного роста памяти.")
body("Аналитическое ядро содержит кольцевой буфер на 50 значений, вычисление среднего и выборочного стандартного отклонения, z-оценку и хранение последних аномалий. Если стандартное отклонение близко к нулю, а новое значение отличается от предыдущих, используется конечное значение z = 1000, чтобы ответ оставался корректным JSON. Горутина-воркер обрабатывает события последовательно, а результат возвращается через буферизованный канал ответа. Redis-клиент [11, 12] пишет события батчами через pipeline (RPUSH, LTRIM, EXPIRE, SET), что снижает накладные расходы и не блокирует обработку запросов.")
body("Экспортируются метрики Prometheus [3]: http_requests_total, request_duration_seconds, anomalies_total, anomaly_rate, current_rps и rolling_avg, а также служебные счётчики Redis и кэша. Реализованы корректное завершение по SIGTERM, периодическое журналирование агрегатов и отдельный pprof-сервер на порту 6060. Объём исходного кода составляет 1714 строк без тестов; тесты занимают 413 строк и охватывают кольцевой буфер, z-оценку, граничные случаи и HTTP API.")
subsection_heading("1.3 Оценка качества аналитической модели")
body("Качество модели оценивалось на воспроизводимом синтетическом ряде из 5000 точек: базовая нагрузка 1000 RPS, медленная синусоида ±45, быстрая ±8 и гауссов шум со среднеквадратическим отклонением 18. Для оценки ложных срабатываний использовался ряд без инъекций аномалий; отдельный тест с 19 инъекциями (spike и drop) применялся для проверки полноты обнаружения. Точность прогноза определялась как 100 %·(1 − MAPE) на участке после прогрева окна; дополнительно измерялась доля прогнозов с ошибкой не более 10 %. Результаты приведены в таблице 1.")
add_table(
    "Таблица 1 – Показатели качества аналитической модели",
    ["Показатель", "Значение", "Комментарий"],
    [
        ["Точность прогноза (1 − MAPE)", "98,28 %", "требование — более 70 %"],
        ["MAPE", "1,72 %", "средняя абсолютная процентная ошибка"],
        ["Прогноз с ошибкой не более 10 %", "100 %", "доля от 4950 оценённых точек"],
        ["Доля ложных срабатываний", "7,68 %", "380 из 4950; требование — менее 10 %"],
        ["Полнота обнаружения инъекций", "100 %", "19 из 19 аномалий"],
    ],
    [5.4, 3.0, 7.6],
)

# ---------------------------------------------------------------------------
# Section 2
# ---------------------------------------------------------------------------
section_heading("2 Контейнеризация, развертывание и мониторинг")
subsection_heading("2.1 Контейнеризация")
body("Сборка выполняется в два этапа: в golang:1.25-alpine компилируется статический бинарник с флагами -trimpath и -s -w при CGO_ENABLED=0, после чего он копируется в gcr.io/distroless/static-debian12:nonroot. Итоговый образ занимает 20,6 МБ и не содержит оболочки. Контейнер запускается от UID 65532 с доступным только для чтения корнем файловой системы и без дополнительных привилегий. Локальная проверка с Redis подтвердила приём 30 фоновых событий и одного выброса (z ≈ 244,8), запись 31 события в Redis, TTL около 3600 с и корректное завершение по SIGTERM. Отдельно проверен режим без Redis: сервис сохраняет работоспособность и сообщает состояние degraded.")
subsection_heading("2.2 Развертывание в Kubernetes")
body("Для развертывания использован кластер K3s v1.37.4+k3s1 [10] в Docker-контейнере с проброшенными API и NodePort. Запуск Kind и Minikube не удался из-за ограничений вложенной контейнеризации; конфигурация Kind и Makefile подготовлены, однако в ходе выполнения работы не применялись. Манифесты приложения и Helm-values [8, 9] не зависят от выбранного способа запуска кластера. Состав развернутых компонентов приведён в таблице 2.")
add_table(
    "Таблица 2 – Компоненты развернутого стенда",
    ["Компонент", "Версия / поставка", "Назначение"],
    [
        ["go-service", "Go 1.25, собственный образ", "HTTP API, аналитика, метрики"],
        ["Redis", "bitnami/redis 28.3.20, Helm", "кэш последних 50 событий, TTL 1 ч"],
        ["NGINX Ingress", "ingress-nginx 4.15.1, Helm", "маршрутизация /ingest, /analyze, /metrics"],
        ["metrics-server", "3.14.0, Helm", "метрики CPU для HPA"],
        ["Prometheus", "prometheus-community 31.3.1", "сбор метрик, правила алертов"],
        ["Alertmanager", "0.35.1", "доставка уведомлений"],
        ["Grafana", "grafana/grafana 10.5.15", "три дашборда, источник данных Prometheus"],
    ],
    [3.4, 5.2, 7.9],
)
body("Deployment go-service содержит две реплики и управляется HPA [4] с целевой загрузкой CPU 70 %, минимумом 2 и максимумом 5 pod'ов. Для контейнера заданы requests 20m CPU и 64Mi памяти, limits 500m и 256Mi; readiness- и liveness-пробы обращаются к /healthz. Ingress [5] публикует пути /ingest, /analyze, /metrics, /healthz и /readyz; YAML-манифесты проверены kubeconform (13 ресурсов, ошибок нет).")
subsection_heading("2.3 Мониторинг и оповещение")
body("Prometheus [3] собирает метрики всех pod'ов go-service каждые 5 с; во время нагрузки число целей увеличилось с 2 до 5, все они находились в состоянии UP. Правило HighAnomalyRate вычисляет sum(rate(anomalies_total[1m])) · 60 и переходит в состояние firing при превышении 5 аномалий в минуту в течение 30 с. Grafana [6] получает данные из Prometheus и содержит три дашборда: RPS & Replicas, Latency и Anomalies & Alerts. На рисунке 2 приведён дашборд RPS & Replicas, на рисунке 3 — Anomalies & Alerts.")
figure(MON / "grafana-rps-final.png", "Рисунок 2 – Дашборд RPS & Replicas во время нагрузочного теста", 16.0)
figure(MON / "grafana-anomalies-final.png", "Рисунок 3 – Дашборд Anomalies & Alerts и состояние алерта HighAnomalyRate", 16.0)
body("В ходе финального теста средняя частота аномалий составила около 1840 в минуту, правило находилось в состоянии firing, а Alertmanager получил активный алерт. Серверная гистограмма запросов показала p95 0,95 мс. Полученные данные подтверждают, что контур обнаружения аномалий и оповещения работает от приёма события до доставки уведомления.")

# ---------------------------------------------------------------------------
# Section 3
# ---------------------------------------------------------------------------
section_heading("3 Нагрузочное тестирование и анализ результатов")
subsection_heading("3.1 Методика испытаний")
body("Испытания проводились Locust 2.48.0 [7] в распределённом режиме: master и два worker-пода в namespace loadtest, 150 пользователей, интенсивность запуска 20 пользователей в секунду. Сценарий содержал 90 % запросов POST /ingest и 10 % GET /analyze; 2 % событий /ingest представляли собой инъектированные выбросы с коэффициентом 2,2–3,2 для проверки детектора и алерта. Длительность испытания составила 5 минут, нагрузка подавалась на ClusterIP NGINX Ingress, то есть проверялся полный путь через ingress.")
body("Предварительные запуски с генератора на локальном хосте показали 1420 RPS и p95 110–290 мс при серверном p95 менее 1 мс. Причиной задержки был путь Windows — Docker Desktop — K3s и ограниченная производительность одного процесса Locust. Перенос генератора внутрь кластера позволил снизить p95 до 16 мс и увеличить пропускную способность.")
subsection_heading("3.2 Результаты нагрузочного тестирования")
body("Всего за 5 минут обработано 556 410 запросов, ошибок не зафиксировано. Основные показатели приведены в таблице 3; динамика масштабирования — в таблице 4.")
add_table(
    "Таблица 3 – Результаты финального нагрузочного тестирования",
    ["Показатель", "Значение"],
    [
        ["Всего запросов / ошибок", "556 410 / 0"],
        ["Пропускная способность (всего / ingest / analyze)", "1854,79 / 1669,28 / 185,51 RPS"],
        ["Задержка Locust: медиана / p95 / p99", "10 / 16 / 21 мс"],
        ["Задержка сервера (Prometheus): p50 / p95 / p99", "0,500 / 0,950 / 0,990 мс"],
        ["Средняя частота аномалий", "около 1840 в минуту"],
        ["Состояние алерта HighAnomalyRate", "firing; Alertmanager получил алерт"],
        ["Рестарты pod'ов go-service / OOM", "0 / 0"],
    ],
    [8.0, 8.5],
)
add_table(
    "Таблица 4 – Динамика масштабирования HPA",
    ["Время (МСК)", "Готовых pod'ов", "Желаемых pod'ов", "CPU, % от request"],
    [
        ["16:52:16", "2", "2", "7"],
        ["16:52:36", "4", "4", "142"],
        ["16:53:06", "5", "5", "513"],
        ["16:53–16:57", "5", "5", "396–492"],
    ],
    [4.2, 3.8, 3.8, 4.7],
)
body("HPA увеличил число реплик с 2 до 4 через 18 с после начала нагрузки и до 5 через 48 с, после чего удерживал максимальное значение до конца испытания. Рост числа pod'ов не сопровождался ошибками или рестартами. Значение CPU на пяти pod'ах достигало 513 % от requests, что указывает на достижение maxReplicas.")
subsection_heading("3.3 Анализ результатов и трудности")
body("Пропускная способность вышла на плато 1,7–1,9 тыс. RPS через 15–20 с после старта и оставалась стабильной. Серверная задержка p95 0,95 мс и p99 0,99 мс практически не зависела от числа pod'ов; end-to-end p95 16 мс и p99 21 мс ниже целевого значения 50 мс. Разница между серверной и сквозной задержкой обусловлена ingress, сетью и обработкой на клиенте.")
body("Настройка HPA с request 20m CPU оказалась чувствительной: при цели 70 % это соответствует 14m на pod, поэтому уже при нагрузке около 150 RPS на pod контроллер выходит на максимум. Для промышленной эксплуатации request следует увеличить до 100–250m и пересчитать целевое значение, а также добавить метрику RPS через Prometheus Adapter. Доля аномалий в тесте определялась инъекциями 2 % выбросов и сопутствующими drop-событиями; для реального трафика порог и минимальное число наблюдений следует настраивать по стоимости ложных срабатываний.")
body("В ходе работы выявлены следующие трудности. Запуск Kind и Minikube не удался из-за ограничений вложенной контейнеризации, поэтому применён K3s. Локальный генератор Locust давал завышенную задержку из-за сетевого пути и нехватки CPU, что потребовало переноса генератора в кластер. При первом запуске HPA значения CPU отображались как unknown до появления метрик metrics-server. Redis-образ bitnami/redis:latest использует плавающий тег, а пароли Grafana и Redis в учебной конфигурации являются учебными значениями; для промышленного использования необходимы закреплённый digest, внешнее хранилище секретов, TLS и постоянное хранилище.")

# ---------------------------------------------------------------------------
# Conclusion
# ---------------------------------------------------------------------------
structural("ЗАКЛЮЧЕНИЕ", page_break=True)
body("В результате выполнения проекта разработан, развернут и испытан высоконагруженный Go-сервис с онлайн-аналитикой аномалий. Реализованы HTTP API, кольцевой буфер на 50 событий, скользящее среднее, z-оценка с порогом 2σ, асинхронная обработка через горутины и каналы, Redis-кэш с деградацией при отказе и экспорт метрик Prometheus. Собраны Docker-образ размером 20,6 МБ, манифесты Kubernetes, Helm-values, три дашборда Grafana и правило Alertmanager.")
body("Нагрузочное тестирование подтвердило достижение целевых показателей: 1854,79 RPS за 5 минут, 556 410 запросов без ошибок, p95 16 мс и p99 21 мс, масштабирование с 2 до 5 pod'ов, срабатывание алерта HighAnomalyRate. Точность прогноза на синтетических данных составила 98,28 %, доля ложных срабатываний — 7,68 %, полнота обнаружения инъекций — 100 %.")
body("Для дальнейшего развития целесообразно увеличить CPU request и пересчитать параметры HPA, включить постоянное хранилище для Prometheus и Redis, закрыть эндпоинт /metrics авторизацией, закрепить теги образов и вынести секреты из репозитория. Полученные результаты и материалы могут быть использованы как основа для учебных и лабораторных работ по разработке и эксплуатации высоконагруженных сервисов.")

# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
structural("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", page_break=True)
sources = [
    "ГОСТ 7.32-2017. Отчет о научно-исследовательской работе. Структура и правила оформления : введ. в действие приказом Росстандарта от 24.10.2017 № 1494-ст. – Москва : Стандартинформ, 2017. – 27 с.",
    "Go Documentation : официальный сайт. – URL: https://go.dev/doc/ (дата обращения: 19.12.2026).",
    "Prometheus Documentation : официальный сайт. – URL: https://prometheus.io/docs/ (дата обращения: 19.12.2026).",
    "Horizontal Pod Autoscaling : Kubernetes Documentation. – URL: https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/ (дата обращения: 19.12.2026).",
    "NGINX Ingress Controller Documentation. – URL: https://kubernetes.github.io/ingress-nginx/ (дата обращения: 19.12.2026).",
    "Grafana Documentation : официальный сайт. – URL: https://grafana.com/docs/ (дата обращения: 19.12.2026).",
    "Locust Documentation. – URL: https://docs.locust.io/ (дата обращения: 19.12.2026).",
    "prometheus-community/helm-charts : репозиторий GitHub. – URL: https://github.com/prometheus-community/helm-charts (дата обращения: 19.12.2026).",
    "Bitnami Charts : репозиторий GitHub. – URL: https://github.com/bitnami/charts (дата обращения: 19.12.2026).",
    "K3s Documentation. – URL: https://docs.k3s.io/ (дата обращения: 19.12.2026).",
    "Redis Documentation. – URL: https://redis.io/docs/latest/ (дата обращения: 19.12.2026).",
    "go-redis : репозиторий GitHub. – URL: https://github.com/redis/go-redis (дата обращения: 19.12.2026).",
]
for i, ref in enumerate(sources, 1):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Cm(1.25)
    p.paragraph_format.first_line_indent = Cm(-1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(f"{i}. {ref}")
    set_run(r)
    md.append(f"{i}. {ref}\n")

# ---------------------------------------------------------------------------
# Appendix A
# ---------------------------------------------------------------------------
structural("ПРИЛОЖЕНИЕ А", page_break=True)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Cm(0)
p.paragraph_format.space_after = Pt(10)
r = p.add_run("Материалы выполнения проекта")
set_run(r, 12)
md.append("### Материалы выполнения проекта\n")
body("Исходные тексты, конфигурация, результаты испытаний и графические материалы размещены в каталоге проекта ~/hw-highload-go. Основные группы файлов перечислены в таблице 5.")
add_table(
    "Таблица 5 – Состав материалов проекта",
    ["Каталог", "Содержимое"],
    [
        ["cmd/, internal/", "исходный код Go-сервиса и модульные тесты"],
        ["deploy/k8s/", "манифесты Namespace, Deployment, Service, HPA, Ingress, ConfigMap, Secret"],
        ["deploy/helm-values/", "values для ingress-nginx, metrics-server, Redis, Prometheus, Grafana"],
        ["deploy/monitoring/", "JSON-дашборды Grafana и описание источника данных"],
        ["loadtest/", "сценарий Locust, манифесты нагрузочного генератора, результаты"],
        ["scripts/", "скрипты сборки, развертывания, тестирования и проверки"],
        ["evidence/", "журналы, метрики, результаты нагрузочных испытаний, рисунки"],
        ["report/", "отчёт в форматах DOCX, PDF и Markdown, презентация"],
    ],
    [4.0, 12.5],
)
body("Запуск сервиса, развертывание, повторение нагрузочного тестирования и проверка мониторинга описаны в файле README.md. Все числовые результаты, приведённые в отчёте, получены в ходе выполненных запусков и сохранены в каталоге evidence.")

doc.save(DOCX_PATH)
md_text = "# Разработка и развертывание высоконагруженного сервиса с ИИ-оптимизацией на Go в Kubernetes\n\n" + "\n".join(md) + "\n"
MD_PATH.write_text(md_text, encoding="utf-8")
print("Wrote", DOCX_PATH)
print("Wrote", MD_PATH)
print("Pages used in abstract:", PAGES)
print("TOC entries without page mapping:", [t for _, t in TOC if t not in toc_map])
