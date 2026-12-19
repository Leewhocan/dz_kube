#!/usr/bin/env python3
"""Build report/report.docx and its Markdown companion report/report.md."""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "report"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
DOCX_PATH = REPORT_DIR / "report.docx"
MD_PATH = REPORT_DIR / "report.md"
MON = ROOT / "evidence" / "monitoring"

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
TEAL = RGBColor(0x0E, 0x6B, 0x75)
GRAY = RGBColor(0x59, 0x5F, 0x69)
LIGHT = "EAF1F7"
HEADER_FILL = "1F3A5F"

md_parts: list[str] = []
table_no = 0
figure_no = 0


def set_run_font(run, name: str, size: float | None = None, bold: bool | None = None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def rich_runs(paragraph, text: str, size: float | None = None, bold_all: bool = False):
    for i, part in enumerate(text.split("**")):
        if not part:
            continue
        run = paragraph.add_run(part)
        run.bold = bold_all or (i % 2 == 1)
        if size is not None:
            run.font.size = Pt(size)
    return paragraph


def para(text: str, *, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after: float = 4, size: float | None = None):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    rich_runs(p, text, size=size)
    md_parts.append(text + "\n")
    return p


def heading(text: str, level: int = 1):
    p = doc.add_heading(level=level)
    run = p.add_run(text)
    if level == 1:
        set_run_font(run, "Calibri", 15, True, NAVY)
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        md_parts.append(f"\n## {text}\n")
    else:
        set_run_font(run, "Calibri", 11.5, True, TEAL)
        p.paragraph_format.space_before = Pt(7)
        p.paragraph_format.space_after = Pt(2)
        md_parts.append(f"\n### {text}\n")
    return p


def bullets(items: list[str]):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        rich_runs(p, item)
        md_parts.append(f"- {item}")
    md_parts.append("")


def shade(cell, fill: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def set_cell_text(cell, text: str, *, bold: bool = False, size: float = 8.5, color=None, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.space_before = Pt(1)
    run = p.add_run(str(text))
    set_run_font(run, "Calibri", size, bold, color)


def table(headers: list[str], rows: list[list[str]], widths: list[float], caption: str = ""):
    global table_no
    table_no += 1
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cap.paragraph_format.space_before = Pt(5)
        cap.paragraph_format.space_after = Pt(2)
        run = cap.add_run(f"Таблица {table_no}. {caption}")
        set_run_font(run, "Calibri", 8.5, True, NAVY)
        md_parts.append(f"\n**Таблица {table_no}. {caption}**\n")
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        set_cell_text(cell, h, bold=True, size=8.5, color=RGBColor(0xFF, 0xFF, 0xFF))
        shade(cell, HEADER_FILL)
    for r_idx, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            set_cell_text(cells[i], v, size=8.5)
            if r_idx % 2 == 1:
                shade(cells[i], LIGHT)
    for row in t.rows:
        for i, width in enumerate(widths):
            row.cells[i].width = Cm(width)
        trPr = row._tr.get_or_add_trPr()
        cantSplit = OxmlElement("w:cantSplit")
        trPr.append(cantSplit)
    headerTrPr = t.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    headerTrPr.append(tblHeader)
    md_parts.append("| " + " | ".join(headers) + " |")
    md_parts.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        md_parts.append("| " + " | ".join(str(v) for v in row) + " |")
    md_parts.append("")
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def image(filename: str, width_cm: float, caption: str):
    global figure_no
    figure_no += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run()
    run.add_picture(str(MON / filename), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(5)
    cr = cap.add_run(f"Рис. {figure_no}. {caption}")
    set_run_font(cr, "Calibri", 8.5, False, GRAY)
    cr.italic = True
    md_parts.append(f"![Рис. {figure_no}. {caption}](../evidence/monitoring/{filename})\n")
    return p


def code_block(text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.left_indent = Cm(0.2)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F2F4F7")
    pPr.append(shd)
    run = p.add_run(text)
    set_run_font(run, "Consolas", 7.6)
    md_parts.append("```text\n" + text + "\n```\n")


def add_page_number_footer(footer):
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Страница ")
    set_run_font(run, "Calibri", 8, False, GRAY)
    for instr in ("PAGE",):
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), instr)
        r = OxmlElement("w:r")
        rPr = OxmlElement("w:rPr")
        sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "16"); rPr.append(sz)
        r.append(rPr)
        t = OxmlElement("w:t"); t.text = "1"; r.append(t)
        fld.append(r)
        p._p.append(fld)
    run = p.add_run(" из ")
    set_run_font(run, "Calibri", 8, False, GRAY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "NUMPAGES")
    r = OxmlElement("w:r"); rPr = OxmlElement("w:rPr"); sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "16"); rPr.append(sz); r.append(rPr)
    t = OxmlElement("w:t"); t.text = "1"; r.append(t); fld.append(r); p._p.append(fld)


doc = Document()
section = doc.sections[0]
section.page_width = Cm(21.0)
section.page_height = Cm(29.7)
section.left_margin = Cm(2.0)
section.right_margin = Cm(2.0)
section.top_margin = Cm(1.8)
section.bottom_margin = Cm(1.7)
section.header_distance = Cm(0.9)
section.footer_distance = Cm(0.8)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(10.5)
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
normal.paragraph_format.line_spacing = 1.12
normal.paragraph_format.space_after = Pt(4)
for name in ("List Bullet",):
    st = styles[name]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)

section.different_first_page_header_footer = True
hp = section.header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
hr = hp.add_run("Учебный проект • высоконагруженный Go-сервис • 2026")
set_run_font(hr, "Calibri", 8, False, GRAY)
add_page_number_footer(section.footer)

doc.core_properties.title = "Разработка и развертывание высоконагруженного сервиса с ИИ-оптимизацией на Go в Kubernetes"
doc.core_properties.author = "Никитос"
doc.core_properties.subject = "Учебный проект: Go, Kubernetes, мониторинг, нагрузочное тестирование"

# ---------------------------------------------------------------------------
# Title page
# ---------------------------------------------------------------------------
for _ in range(3):
    doc.add_paragraph()
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("УЧЕБНЫЙ ПРОЕКТ")
set_run_font(r, "Calibri", 12, True, TEAL)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(14)
p.paragraph_format.space_after = Pt(6)
r = p.add_run("Разработка и развертывание\nвысоконагруженного сервиса\nс ИИ-оптимизацией на Go в Kubernetes")
set_run_font(r, "Calibri", 25, True, NAVY)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Отчёт о выполнении проекта")
set_run_font(r, "Calibri", 14, False, GRAY)

for _ in range(2):
    doc.add_paragraph()
# Accent line / key result box
t = doc.add_table(rows=1, cols=1)
t.alignment = WD_TABLE_ALIGNMENT.CENTER
cell = t.rows[0].cells[0]
shade(cell, "EAF1F7")
set_cell_text(cell, "1 854,79 RPS  •  p95 16 мс  •  0 ошибок  •  HPA 2 → 5 pod'ов\n3 дашборда  •  HighAnomalyRate firing  •  Docker-образ 20,6 МБ", size=10.5, bold=True, color=NAVY)

for _ in range(3):
    doc.add_paragraph()
info = [
    ("Автор", "Никитос"),
    ("Дата", "19 декабря 2026 г."),
    ("Стек", "Go 1.25/1.27, Docker, Kubernetes (K3s v1.37.4), Helm, NGINX Ingress, Redis, Prometheus, Grafana, Alertmanager, Locust"),
    ("Репозиторий", "~/hw-highload-go"),
]
for label, value in info:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(2.6)
    r = p.add_run(label + ": ")
    set_run_font(r, "Calibri", 10, True, NAVY)
    r = p.add_run(value)
    set_run_font(r, "Calibri", 10, False, GRAY)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(20)
r = p.add_run("Содержание: введение • архитектура • Go-сервис и качество модели • контейнеризация • Kubernetes • мониторинг • нагрузочное тестирование • анализ трендов • трудности • выводы • источники • приложение")
set_run_font(r, "Calibri", 8.5, False, GRAY)
doc.add_page_break()

# ---------------------------------------------------------------------------
# 1. Introduction
# ---------------------------------------------------------------------------
heading("1. Введение")
para("Цель проекта — спроектировать, реализовать, развернуть и испытать под нагрузкой Go-сервис, который принимает поток телеметрии (CPU и RPS), в реальном времени считает скользящее среднее, обнаруживает аномалии z-score и предоставляет метрики для наблюдаемости. Сервис должен выдерживать не менее 1000 запросов в секунду, масштабироваться в Kubernetes и быть наблюдаемым через Prometheus, Grafana и Alertmanager.")
para("Под «ИИ-оптимизацией» в рамках этого проекта понимается интерпретируемая онлайн-модель: rolling average как one-step-ahead прогноз и z-score как статистический детектор аномалий. Это не генеративный ИИ и не LLM; выбранный подход детерминирован, быстр (микросекунды на событие), не требует GPU и хорошо объясняется. Требования к качеству сформулированы измеримо: точность прогноза >70% и доля ложных срабатываний <10% на синтетических данных.")
para("Проект выполнен полностью на реальном окружении. Все числа в отчёте взяты из сохранённых артефактов: JSON/CSV/логов, сырых ответов Prometheus API, результатов Locust и скриншотов Grafana. Репозиторий с исходниками, манифестами и доказательствами находится в ~/hw-highload-go; карта артефактов — в приложении А.")
para("Ключевые результаты: финальный пятиминутный тест выдержал **556 410 запросов** с **0 ошибок** при **1 854,79 RPS**; p95 end-to-end составил **16 мс**, p99 — 21 мс; серверный p95 — **0,95 мс**; HPA масштабировал Deployment с 2 до 5 pod'ов; правило HighAnomalyRate перешло в firing и было доставлено в Alertmanager; Docker-образ занимает **20,6 МБ**; точность синтетического прогноза — **98,28%**, false positive rate — **7,68%**.")

# ---------------------------------------------------------------------------
# 2. Architecture
# ---------------------------------------------------------------------------
heading("2. Архитектура")
para("Сервис построен вокруг асинхронного конвейера обработки событий. HTTP-обработчик не выполняет тяжёлую работу: он валидирует запрос, кладёт событие в буферизованный канал и ждёт результат от единственного воркера. Воркер последовательно обновляет кольцевой буфер и метрики, а запись в Redis вынесена в отдельную goroutine и батчируется. Такая схема устраняет блокировки на сетевом I/O в hot path и даёт предсказуемую latency.")
code_block(
"""  Locust master + 2 worker pod'а (namespace loadtest, 150 users)\n"""
"""                 |  HTTP: 90% POST /ingest, 10% GET /analyze\n"""
"""                 v\n"""
"""  NGINX Ingress (NodePort 30080 --> localhost:8080)\n"""
"""                 |\n"""
"""                 v\n"""
"""  Service go-service :80  -->  Deployment go-service (2..5 pod'ов, HPA CPU 70%)\n"""
"""                                   |                    |\n"""
"""                                   | Redis (go-redis)   | /metrics scrapes (5 s)\n"""
"""                                   v                    v\n"""
"""                            redis-master-0      Prometheus + Alertmanager\n"""
"""                                                     ^          |\n"""
"""                                                     |          v\n"""
"""                                                  Grafana   HighAnomalyRate > 5/min\n"""
)
para("Компоненты и их роли приведены в таблице 1. Kubernetes-развёртывание использует Helm для ingress-nginx, metrics-server, Redis (bitnami/redis), Prometheus и Grafana; приложение, HPA и Ingress описаны обычными YAML-манифестами и применяются через kubectl.")
table(
    ["Компонент", "Версия / поставка", "Роль"],
    [
        ["go-service", "Go 1.25 (сборка), собственный образ 20,6 МБ", "HTTP API, аналитика, метрики, pprof"],
        ["Redis", "bitnami/redis 28.3.20 (Redis 8.10.5), Helm", "Кэш последних 50 событий и агрегат, TTL 1 ч"],
        ["NGINX Ingress", "ingress-nginx 4.15.1 (controller 1.15.1), Helm", "Маршрутизация /ingest, /analyze, /metrics, /healthz"],
        ["metrics-server", "3.14.0 (0.9.0), Helm", "CPU-метрики для HPA"],
        ["Prometheus", "prometheus-community 31.3.1 (3.17.0), Helm", "Scrape go-service каждые 5 с, правила алертов"],
        ["Alertmanager", "subchart 0.35.1", "Доставка алерта HighAnomalyRate"],
        ["Grafana", "grafana/grafana 10.5.15 (12.3.1), Helm", "3 провижиненных дашборда, datasource Prometheus"],
        ["Locust", "locustio/locust 2.48.0, 1 master + 2 worker pod'а", "Нагрузочный генератор (in-cluster)"],
    ],
    [2.7, 6.2, 8.1],
    "Компоненты стенда",
)

# ---------------------------------------------------------------------------
# 3. Go service
# ---------------------------------------------------------------------------
heading("3. Go-сервис и качество модели")
para("Сервис реализован на стандартной библиотеке net/http (Go 1.22+ pattern routing) без тяжёлых фреймворков. Код разделён на пакеты analytics, api, cache, config, metrics и service; точка входа — cmd/service/main.go. Всего 1 714 строк исходного кода без тестов и 413 строк тестов; требование «200–300+ строк» перевыполнено. Сборка и проверки: go build, go vet и go test — без ошибок; gofmt не находит отклонений.")
bullets([
    "**HTTP API.** POST /ingest принимает JSON {timestamp, cpu, rps}; timestamp — Unix-секунды, миллисекунды, RFC3339 или отсутствует; неизвестные поля, NaN/Inf, неверные диапазоны и несколько JSON-объектов отклоняются. GET /analyze возвращает rolling average, прогноз, статистику окна, последние 20 аномалий и состояние кэша; GET /metrics — Prometheus-экспозицию; GET /healthz и /readyz — состояние процесса.",
    "**Аналитика.** Кольцевой буфер хранит 50 значений RPS. Rolling average считается по окну с новым событием; z-score — по предыдущему окну: z=(x−μ)/σ, σ — выборочное стандартное отклонение, |z|>2.0 — аномалия. Первые 10 событий — прогрев. Это не даёт выбросу замаскировать себя за счёт раздутого σ. Для постоянного окна и отличного значения используется конечный z=1000, чтобы JSON оставался корректным.",
    "**Конкурентность.** Goroutine-воркер читает из канала ingestCh (16 384); результат возвращается через буферизованный reply-канал. Cache writer батчит записи (250 мс / до 512) и пишет в Redis pipeline (RPUSH, LTRIM, EXPIRE, SET). Переполнение очереди ingest → 503 + Retry-After (backpressure). При недоступности Redis ingest продолжает работать в памяти; /healthz возвращает degraded, redis_up=0.",
    "**Метрики.** http_requests_total (method, route, status), request_duration_seconds (гистограмма), anomalies_total, anomaly_rate, current_rps, rolling_avg; дополнительно ingest_events_total, redis_up, redis_errors_total, cache_events_total, cache_dropped_total, go_service_build_info.",
    "**Надёжность.** ReadHeaderTimeout 2 с, ReadTimeout 5 с, WriteTimeout 10 с; лимит тела 1 МБ; graceful shutdown по SIGTERM: http.Server.Shutdown → закрытие stopCh → дозапись Redis → закрытие клиента. pprof вынесен на отдельный порт 6060 и не публикуется через Service.",
])
para("Качество модели измерено офлайн на воспроизводимом синтетическом ряде из 5000 точек: база 1000 RPS, медленная синусоида ±45, быстрая ±8, гауссов шум σ=18, без инъекций аномалий. Accuracy определена как 100%·(1−MAPE) по прогнозам на полном окне; within10 — доля ошибок не более 10%; FP — доля ложных срабатываний детектора на чистом ряде после прогрева. Отдельный тест с 19 инъекциями (spike/drop) проверяет recall. Результаты — в таблице 2.")
table(
    ["Метрика", "Значение", "Комментарий"],
    [
        ["Evaluated samples", "4 950", "после прогрева окна (50)"],
        ["Forecast accuracy (1−MAPE)", "98,28%", "требование >70%"],
        ["Forecast within 10%", "100,00%", "доля ошибок ≤10%"],
        ["MAPE", "1,72%", "средняя абсолютная процентная ошибка"],
        ["False positive rate", "7,68% (380 / 4 950)", "требование <10%"],
        ["Recall на инъекциях", "100% (19 / 19)", "spike и drop поочерёдно"],
        ["go test ./… / go vet", "PASS / без замечаний", "включая API, кольцевой буфер, z-score, краевые случаи"],
    ],
    [4.4, 4.8, 7.8],
    "Качество аналитической модели и тестов",
)
para("Значение accuracy >70% достигается с запасом; FP 7,68% ниже порога 10%, но не «идеально ноль» — это ожидаемая цена порога 2σ на гауссовом шуме (теоретически около 4,6% для двустороннего критерия при большой выборке; добавка связана с конечным окном и сезонной составляющей). В продакшене порог и минимальное число наблюдений стоит настраивать по стоимости ложных срабатываний и пропусков.")

# ---------------------------------------------------------------------------
# 4. Containerization
# ---------------------------------------------------------------------------
heading("4. Контейнеризация")
para("Dockerfile многоступенчатый: сборка в golang:1.25-alpine с CGO_ENABLED=0, флагами -trimpath -s -w и LD-флагом версии; финальный образ — gcr.io/distroless/static-debian12:nonroot, запуск от UID 65532, только статический бинарник. Размер готового образа по docker images — **20,6 МБ** (требование <300 МБ). В Kubernetes контейнер работает с read-only root filesystem, allowPrivilegeEscalation=false и сброшенными capabilities.")
code_block(
"""FROM golang:1.25-alpine AS build\n"""
"""COPY go.mod go.sum ./ ; RUN go mod download\n"""
"""COPY cmd ./cmd ; COPY internal ./internal\n"""
"""RUN CGO_ENABLED=0 GOOS=linux go build -trimpath \\\n"""
"""      -ldflags="-s -w -X main.version=${VERSION}" -o /out/go-service ./cmd/service\n"""
"""FROM gcr.io/distroless/static-debian12:nonroot\n"""
"""COPY --from=build /out/go-service /go-service\n"""
"""USER 65532:65532 ; EXPOSE 8080 6060 ; ENTRYPOINT ["/go-service"]\n"""
)
para("Локальный smoke (compose.yaml: Redis 7 + go-service) прошёл: 30 baseline-событий и одно spike-событие, anomaly=true, z≈244,8, 31 запись в Redis (LLEN=31), TTL≈3600 с, /healthz=ok, cache.healthy=true. При остановке контейнера в логе появились строки «shutdown signal received» и «service stopped» — graceful shutdown подтверждён. Отдельно проверен degraded-режим без Redis: сервис стартует, принимает события, health=degraded, redis_up=0. Логи и JSON — в evidence/docker/ и evidence/go/degraded-mode/.")

# ---------------------------------------------------------------------------
# 5. Kubernetes
# ---------------------------------------------------------------------------
heading("5. Kubernetes-развёртывание")
para("В этой сессии DSH-песочница заблокировала вложенный docker для Kind и Minikube: kind и minikube вызывают docker как дочерний процесс и получают permission denied к named pipe, хотя прямой docker работает. Поэтому фактический кластер — **K3s v1.37.4+k3s1 в Docker-контейнере** с проброшенными API (6443) и NodePort ingress-nginx (8080→30080). Это полноценный Kubernetes; манифесты и Helm-values не менялись. Kind-конфиг (deploy/k8s/kind-config.yaml), Makefile и инструкция для обычной машины приложены; Kind-путь в этой среде не проверялся. Подробности — docs/platform-decision.md.")
para("Приложение описано в deploy/k8s: Namespace, ConfigMap, Secret (Redis и Grafana, dev-only), Deployment go-service (2 реплики, probes, requests 20m/64Mi, limits 500m/256Mi, PDB minAvailable=1), Service, HPA (autoscaling/v2, CPU 70%, min 2, max 5), Ingress (NGINX, /ingest, /analyze, /metrics, /healthz, /readyz). Redis установлен Helm-релизом bitnami/redis 28.3.20 (standalone, auth из Secret, persistence выключена, maxmemory 128mb/allkeys-lru). YAML проверен kubeconform: 13 ресурсов из 7 файлов, все Valid; Helm-шаблоны рендерятся без ошибок.")
table(
    ["Параметр HPA", "Значение"],
    [
        ["scaleTargetRef", "Deployment/go-service"],
        ["minReplicas / maxReplicas", "2 / 5"],
        ["metric", "Resource CPU, averageUtilization 70%"],
        ["scaleUp", "stabilization 0 с; 100%/30 с или +2 pod/30 с, selectPolicy Max"],
        ["scaleDown", "stabilization 300 с; 50%/60 с"],
        ["факт финального теста", "2 → 4 (16:52:36) → 5 (16:53:06); пик 5; CPU 396–513% от request"],
    ],
    [5.2, 11.8],
    "HPA: конфигурация и фактическое поведение",
)
para("Примечание к requests: 20m CPU выбраны осознанно для однонодового lab-кластера. При цели 70% это 14m на pod, поэтому нагрузка ~1,85 тыс. RPS доводит HPA до max=5. В продакшене request нужно подбирать по CPU-профилю (например, 100–250m), иначе HPA будет постоянно упираться в максимум. Лимит 500m при этом не достигается: на 5 pod'ах суммарное потребление составляло около 0,9–1,0 cores.")
para("Ingress опубликован через NodePort 30080; в K3s он проброшен на localhost:8080. Проверка через Ingress: /healthz, /analyze, /ingest, /metrics и /readyz вернули 200; /analyze показал cache.enabled=true и cache.healthy=true. Для Prometheus используется kubernetes_sd endpoints в namespace highload (service go-service, port http), scrape interval 5 с; kube-state-metrics, node-exporter и pushgateway отключены для экономии. В кластерах с Prometheus Operator это можно заменить на ServiceMonitor, но без него выбран статический scrape-конфиг.")

# ---------------------------------------------------------------------------
# 6. Monitoring
# ---------------------------------------------------------------------------
heading("6. Мониторинг и алертинг")
para("Prometheus 3.17.0 собирает метрики go-service со всех pod'ов (до теста — 2 таргета, после масштабирования — 5), а также сам себя. Все go-service-таргеты в состоянии UP; проверка выполнена через /api/v1/targets. Правило алерта HighAnomalyRate загружено (health=ok), выражение: sum(rate(anomalies_total[1m])) * 60 > 5, for: 30s, severity=warning. В финальном тесте аномалии инжектировались с частотой ~2% (spike ×2,2–3,2), поэтому средняя частота составила ~1 840/мин; правило перешло в firing, Prometheus вернул ALERTS{alertname=\"HighAnomalyRate\", alertstate=\"firing\"}, а Alertmanager — active-алерт (startsAt 13:52:51 UTC).")
para("Grafana 12.3.1 получила datasource Prometheus и три дашборда через ConfigMap + k8s-sidecar: «Highload Go - RPS & Replicas», «Highload Go - Latency», «Highload Go - Anomalies & Alerts». Каждый содержит 8 панелей: stat-карточки и временные ряды. Анонимный Viewer включён для удобства проверки; admin-пароль хранится в Secret grafana-admin. Ниже — скриншоты дашбордов за период финального теста (16:52:30–16:57:00 MSK).")
image("grafana-rps-final.png", 16.2, "Grafana: RPS & Replicas — 5 pod'ов, ~1,88 тыс. req/s, 0 ошибок 5xx; виден рост реплик 2→5")
image("grafana-anomalies-final.png", 16.2, "Grafana: Anomalies & Alerts — ~2 тыс. аномалий/мин, статус HighAnomalyRate FIRING")
para("Метрики подтверждают, что серверная latency находится в субмиллисекундном диапазоне, а аномалии и алерт работают end-to-end: от инъекции в Locust до отображения в Grafana и получения в Alertmanager. JSON-выгрузки правил, таргетов, алертов и дашбордов сохранены в evidence/monitoring/; PNG-скриншоты — там же (screenshots.md).")

# ---------------------------------------------------------------------------
# 7. Load testing
# ---------------------------------------------------------------------------
heading("7. Нагрузочное тестирование")
para("Финальный тест: Locust 2.48.0, распределённый запуск — master pod и 2 worker pod'а в namespace loadtest, 150 пользователей, spawn-rate 20/с, pacing 0,08 с, 90% POST /ingest и 10% GET /analyze, 2% spike-инъекций. Цель — ClusterIP NGINX Ingress, то есть проверяется полный путь через ingress, а не прямой pod. Длительность — 5 минут (13:52:18–13:57:18 UTC). HPA перед тестом был сброшен к 2 репликам. Отдельный monitor каждые 5 с снимал HPA/pod'ы/CPU.")
para("Сначала генератор запускался на хосте через Docker Desktop port-mapping. Это дало 1 420 RPS, но p95 110–290 мс при серверном p95 <1 мс; ingress не был насыщен по CPU, а локальный Locust — один Python-процесс — упирался в собственный CPU и сетевой путь Windows→Docker→K3s. Перенос генератора внутрь кластера (2 worker'а) устранил артефакт: p95 снизился до 14–16 мс, RPS вырос до 1 855. Сравнение — в таблице 4.")
table(
    ["Прогон", "Где Locust", "Users / время", "RPS", "p95 end-to-end", "Комментарий"],
    [
        ["calibrate", "хост, 1 процесс", "150 / 1 мин", "1 420,19", "110 мс", "HPA 2→5; серверный p95 0,96 мс"],
        ["ingressprobe", "хост, 1 процесс", "150 / 40 с", "760,80", "290 мс", "нестабильно; ingress CPU 86–134m"],
        ["distributed-before", "хост, 2 worker", "150 / 1 мин", "862,09", "240 мс", "клиентский CPU/сеть; сервер быстрый"],
        ["calibrate-k8s", "в кластере, 2 worker", "120 / 1 мин", "1 438,36", "14 мс", "HPA уже на 5; p99 17 мс"],
        ["final-k8s", "в кластере, 2 worker", "150 / 5 мин", "1 854,79", "16 мс", "HPA 2→5; 0 ошибок"],
    ],
    [2.5, 3.0, 2.4, 1.9, 2.3, 4.9],
    "Калибровки и финальный прогон",
)
table(
    ["Метрика", "Значение"],
    [
        ["Запросов всего / ошибок", "556 410 / 0 (0,00%)"],
        ["RPS (Locust): всего / ingest / analyze", "1 854,79 / 1 669,28 / 185,51"],
        ["Latency Locust: median / p95 / p99 / max", "10 / 16 / 21 / 74 мс"],
        ["Latency сервера (Prometheus): p50 / p95 / p99", "0,500 / 0,950 / 0,990 мс"],
        ["Аномалии в среднем", "~1 840 / мин (инжекция ~2%)"],
        ["HPA: старт → 4 → 5 pod'ов", "2 → 16:52:36 → 16:53:06; пик 5"],
        ["CPU относительно request (пик)", "513% при цели 70%; HPA у maxReplicas"],
        ["Рестарты / OOM go-service", "0 / 0"],
        ["Алерт HighAnomalyRate", "firing; Alertmanager active (startsAt 13:52:51 UTC)"],
    ],
    [7.0, 10.0],
    "Итоги финального пятиминутного теста",
)
image("grafana-latency-final.png", 16.2, "Grafana: Latency — серверный p95 0,950 мс, p99 0,990 мс во время нагрузки")
para("HPA-динамика (таблица 6) показывает, что масштабирование успевает за нагрузкой: первые 4 pod'а готовы через ~18 с после начала нагрузки, 5 — через ~48 с. Время реакции HPA складывается из окна метрик metrics-server (15 с), периода синхронизации HPA (~15 с) и времени старта pod'а. При этом за весь тест не было ошибок 5xx и рестартов; PDB гарантирует сохранение хотя бы одного pod'а при добровольных вытеснениях.")
table(
    ["Время (MSK)", "Готовых pod'ов", "HPA desired", "CPU % от request", "Событие"],
    [
        ["16:52:16", "2", "2", "7", "старт нагрузки, HPA на минимуме"],
        ["16:52:36", "4", "4", "142", "первые 4 pod'а готовы"],
        ["16:53:06", "5", "5", "513", "масштаб до максимума"],
        ["16:53:21 … 16:57:16", "5", "5", "396–492", "стабильная работа на 5 pod'ах"],
    ],
    [3.8, 2.6, 2.6, 3.4, 4.6],
    "HPA-таймлайн по данным monitor (каждые 5 с)",
)

# ---------------------------------------------------------------------------
# 8. Trends
# ---------------------------------------------------------------------------
heading("8. Анализ трендов")
para("**Пропускная способность.** RPS выходит на плато примерно через 15–20 с после старта нагрузки и держится в диапазоне 1,7–1,9 тыс. RPS. Просадок, связанных с масштабированием, не видно: рост числа pod'ов сопровождается плавным перераспределением трафика. После остановки теста RPS падает практически до нуля; HPA удерживает 5 реплик как минимум 300 с (stabilization window), после чего начинает снижаться. Это ожидаемое поведение и хороший компромисс против флаппинга.")
para("**Latency.** Серверная latency (по гистограмме) стабильна: p50 ≈ 0,5 мс и не зависит от числа pod'ов; p95 ≈ 0,95 мс. End-to-end p95 в кластере — 16 мс, p99 — 21 мс, что существенно ниже целевых 50 мс. Разница между серверной и end-to-end latency — это ingress, сеть и обработка на клиенте; в локальном варианте она достигала 110–290 мс и полностью определялась стендом, а не сервисом. Для SLO разумно фиксировать обе метрики отдельно.")
para("**Аномалии и прогноз.** На синтетическом ряде rolling average даёт accuracy 98,28% (MAPE 1,72%), а z-score — FP 7,68% и recall 100% на инъекциях. В нагрузочном тесте инжектируется 2% spike'ов; детектор фиксирует их, а также часть последующих drop-событий из-за роста σ в окне, поэтому наблюдаемая частота аномалий (~1 840/мин) выше 2% от 1 669 ingest-событий/с. Это ожидаемо для простого z-score; при необходимости можно перейти к residual-based z-score или робастной оценке σ (MAD), но в рамках требований текущая модель достаточна. Алерт с порогом 5/мин срабатывает с большим запасом и остаётся в firing на всём интервале нагрузки.")
para("**Масштабирование.** HPA на 70% CPU от request 20m — очень чувствительная настройка: уже при ~150 RPS на pod он выходит на максимум. Для лабораторного однонодового стенда это удобно (видно 2→5), но в продакшене приведёт к избыточному масштабированию и конкуренции за узлы. Рекомендация: увеличить request до 100–250m и пересчитать target, а также добавить второй тип метрики (RPS через Prometheus Adapter) для более точного масштабирования по нагрузке.")

# ---------------------------------------------------------------------------
# 9. Difficulties
# ---------------------------------------------------------------------------
heading("9. Трудности и решения")
bullets([
    "**Kind и Minikube не стартуют под DSH-песочницей.** Вложенный docker получает permission denied к named pipe; Minikube не может писать в ~/.minikube. Решение: K3s в Docker-контейнере с пробросом API/NodePort; Kind-конфиг и Makefile оставлены для обычной машины. Логи: evidence/k8s/kind-create.log, minikube-create.log.",
    "**Локальный Locust давал p95 110–290 мс.** Диагностика: серверный p95 <1 мс, ingress CPU не насыщен. Причина — путь Windows→Docker Desktop→K3s и один CPU локального Locust. Решение: in-cluster распределённый Locust; p95 16 мс. До/после: docs/loadtest.md.",
    "**kubectl cp на Windows** не принимает абсолютный путь C:\\... (двоеточие трактуется как remote). Решение: относительные пути в run-loadtest-k8s.ps1; копирование через results sidecar (busybox).",
    "**Первый pod-smoke дал 32 sample вместо 31**: до него ingress-smoke отправил один POST /ingest в тот же pod. Pod'ы перезапущены, smoke повторён; попытка сохранена в evidence/k8s/attempts/.",
    "**Redis-образ bitnami:latest** — rolling tag; для прода закрепить digest. В lab использован latest из-за доступности тегов Bitnami; предупреждение Helm сохранено.",
    "**HPA: unknown → valid.** Сразу после старта metrics-server/HPA показывали <unknown>/70% (2–3 warn-события). После появления метрик состояние стало ScalingActive/ValidMetricFound; это нормальный прогрев, а не ошибка.",
    "**Секреты и отсутствие TLS/PV.** Dev-секреты лежат в репозитории; Prometheus/Alertmanager без PV; /metrics опубликован. Всё это ограничения lab, перечисленные в README; для прода — Sealed Secrets/External Secrets, TLS, persistence и закрытие /metrics.",
])

# ---------------------------------------------------------------------------
# 10. Conclusions
# ---------------------------------------------------------------------------
heading("10. Выводы")
bullets([
    "Цель проекта достигнута: сервис выдерживает ~1,85 тыс. RPS на 5-минутном тесте с p95 16 мс и нулевой долей ошибок; HPA масштабирует 2→5; алерт по аномалиям срабатывает и доставляется в Alertmanager.",
    "Требования к качеству модели выполнены с запасом: accuracy 98,28% (>70%), FP 7,68% (<10%), recall 100% на инъекциях; тесты и офлайн-бенчмарк воспроизводимы.",
    "Полный стек наблюдаемости (Prometheus + Grafana + Alertmanager) и три дашборда позволяют видеть RPS, latency, anomaly rate и реплики; PNG-скриншоты и JSON-выгрузки сохранены.",
    "Контейнеризация компактна (20,6 МБ, distroless) и безопасна по умолчанию (non-root, read-only rootfs, drop ALL).",
    "Главный вывод по производительности: при измерении latency важно разделять серверную и end-to-end составляющие. Наш сервис обрабатывает запрос за доли миллисекунды; наблюдавшиеся 110–290 мс были артефактом локального стенда и исчезли после переноса генератора в кластер.",
    "Для продакшена рекомендуется: поднять CPU request, включить persistence для Prometheus/Redis, закрыть /metrics, закрепить теги образов и вынести секреты. Это не влияет на выполнение учебных критериев, но важно для эксплуатации.",
])

# ---------------------------------------------------------------------------
# 11. Sources
# ---------------------------------------------------------------------------
heading("11. Источники")
sources = [
    "Go documentation — https://go.dev/doc/",
    "Prometheus client_golang — https://github.com/prometheus/client_golang",
    "go-redis — https://github.com/redis/go-redis",
    "Kubernetes Horizontal Pod Autoscaling — https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/",
    "NGINX Ingress Controller — https://kubernetes.github.io/ingress-nginx/",
    "Prometheus documentation — https://prometheus.io/docs/",
    "Grafana documentation — https://grafana.com/docs/",
    "Locust documentation — https://docs.locust.io/",
    "prometheus-community/helm-charts — https://github.com/prometheus-community/helm-charts",
    "Bitnami charts — https://github.com/bitnami/charts",
    "K3s documentation — https://docs.k3s.io/",
    "Репозиторий проекта и evidence: ~/hw-highload-go (README.md, docs/, evidence/)",
]
for s in sources:
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.space_after = Pt(1)
    r = p.add_run(s)
    set_run_font(r, "Calibri", 9)
    md_parts.append(f"1. {s}")

# ---------------------------------------------------------------------------
# Appendix A
# ---------------------------------------------------------------------------
heading("Приложение А. Состав репозитория и доказательства")
table(
    ["Путь", "Содержимое"],
    [
        ["cmd/, internal/", "исходники Go-сервиса и тесты"],
        ["deploy/k8s/", "Namespace, ConfigMap, Secret, Deployment/Service/PDB, HPA, Ingress, kind-config, monitoring ConfigMaps"],
        ["deploy/helm-values/", "values для ingress-nginx, metrics-server, redis, prometheus, grafana"],
        ["deploy/monitoring/", "3 JSON-дашборда и datasource"],
        ["loadtest/", "locustfile.py, K8s-манифесты Locust, локальные результаты"],
        ["scripts/", "start-k3s.ps1, install-platform.ps1, reset-hpa.ps1, run-loadtest-k8s.ps1, verify-monitoring.mjs, build_report.py, generate_dashboards.py и др."],
        ["evidence/go/", "go test/vet, line-count, synthetic-eval.json, smoke, degraded-mode"],
        ["evidence/docker/", "docker build, image inspect, smoke с Redis, redis-cache.txt, graceful shutdown"],
        ["evidence/k8s/", "логи установки/применения, HPA describe, get all, smoke, K3s, неудачные Kind/Minikube"],
        ["evidence/monitoring/", "targets, rules, alerts, dashboards, datasources, 3 PNG"],
        ["evidence/loadtest/", "калибровки, финальные CSV/HTML/логи, hpa-monitor, Prometheus-выгрузки, final-summary"],
        ["report/", "report.docx, report.pdf (при наличии), report.md, slides.pptx"],
        ["docs/", "architecture.md, loadtest.md, platform-decision.md, acceptance-checklist.md"],
    ],
    [4.2, 12.8],
    "Карта репозитория и доказательств",
)
para("Полный перечень файлов evidence — в evidence/README.md. Все результаты в отчёте воспроизводимы командами из README; сырые данные не редактировались (кроме форматирования/копирования).")

# Footer with page numbers is already configured; save.
doc.save(DOCX_PATH)
MD_PATH.write_text("# Разработка и развертывание высоконагруженного сервиса с ИИ-оптимизацией на Go в Kubernetes\n\n"
                   "> Это Markdown-компаньон отчёта `report/report.docx`. Основной документ — DOCX/PDF; здесь тот же текст для чтения и diff.\n\n"
                   + "\n".join(md_parts) + "\n", encoding="utf-8")
print("Wrote", DOCX_PATH)
print("Wrote", MD_PATH)

