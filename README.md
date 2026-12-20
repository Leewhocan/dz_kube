# Высоконагруженный Go-сервис с онлайн-аналитикой аномалий

Учебный проект: сервис на Go принимает телеметрию (`timestamp`, `cpu`, `rps`), считает
rolling average (окно 50), детектирует аномалии z-score (порог 2σ, окно 50), отдаёт
метрики Prometheus и разворачивается в Kubernetes с HPA, NGINX Ingress, Redis,
Prometheus, Grafana и Alertmanager.

**Итоги (реальные прогоны, 19.12.2026):**

| Критерий | Результат | Доказательство |
|---|---|---|
| Go-сервис ≥200–300 строк, ≥1000 RPS | 1 714 строк кода (без тестов), **1 854,79 RPS** в финальном 5-минутном тесте | `evidence/go/line-count.txt`, `evidence/loadtest/final-k8s/final_stats.csv` |
| Точность прогноза >70%, FP <10% | accuracy **98,28%** (1−MAPE), FP **7,68%** | `evidence/go/synthetic-eval.json`, `evidence/go/go-test.txt` |
| Kubernetes: Go 2 реплики, Redis Helm, HPA 70%/2–5, Ingress | развёрнуто; HPA **2 → 4 → 5** | `evidence/k8s/`, `evidence/loadtest/final-k8s/hpa-monitor.csv` |
| Prometheus + Grafana + 3 дашборда + алерт | 3 дашборда, правило `HighAnomalyRate` **firing** | `evidence/monitoring/`, `evidence/loadtest/final-summary.md` |
| Нагрузочный тест 5 минут, latency <50 мс | **556 410** запросов, 0 ошибок, p95 **16 мс**, p99 21 мс | `evidence/loadtest/final-k8s/final_stats.csv` |
| Docker-образ <300 МБ | **20,6 МБ** (distroless, статический бинарник) | `evidence/docker/docker-images.txt` |
| Отчёт, презентация, git, README | `report/report.docx` (+PDF) — 13 страниц по ГОСТ 7.32-2017, `report/slides.pptx`, README | `report/`, `docs/` |
| Доказательства | исходники, YAML, логи, JSON, CSV, HTML, 3 PNG, скриншоты | `evidence/` |

> **Важно о среде.** Kind и Minikube не смогли запустить вложенный `docker` (прямой
> `docker` при этом работал). Поэтому фактический кластер —
> **K3s v1.37.4+k3s1 в Docker-контейнере** с проброшенными API (6443) и NodePort
> ingress-nginx (8080→30080). Это полноценный Kubernetes; манифесты, Helm-values, HPA,
> Ingress, Prometheus и Grafana не менялись. Kind-конфиг и Makefile для обычной машины
> приложены, но в ходе этой работы Kind-путь не проверялся. Подробности и логи ошибок —
> `docs/platform-decision.md`, `evidence/k8s/kind-create.log`, `evidence/k8s/minikube-create.log`.

## Архитектура

```mermaid
flowchart LR
    L["Locust master + 2 worker pod'а\n(namespace loadtest, 150 users)"] -->|HTTP 90% /ingest, 10% /analyze| ING["NGINX Ingress\nNodePort 30080 → localhost:8080"]
    ING --> SVC["Service go-service :80"]
    SVC --> P1["go-service pod #1\nGo + worker + /metrics"]
    SVC --> P2["go-service pod #2..5\nHPA: CPU 70%, min 2, max 5"]
    P1 --> R[("Redis master\nbitnami/redis Helm\nпароль из Secret")]
    P2 --> R
    P1 -. "/metrics каждые 5с" .-> PR["Prometheus\n+ правила алертов"]
    P2 -. "/metrics" .-> PR
    PR --> AM["Alertmanager\nHighAnomalyRate > 5/мин"]
    GF["Grafana\n3 provisioned dashboards"] --> PR
```

Поток обработки одного события: HTTP-обработчик → валидация → буферизованный канал
(16 384) → goroutine-воркер → кольцевой буфер на 50 событий → rolling average / z-score →
ответ, метрики Prometheus и неблокирующая отправка в очередь Redis-кэша. Redis-писатель
батчит записи (250 мс / до 512 событий) и при недоступности Redis не влияет на ingest:
сервис переходит в degraded-режим (`redis_up=0`, `/healthz` → `degraded`).
Отдельная goroutine раз в 10 с пишет агрегаты в JSON-лог.

Подробнее: `docs/architecture.md`.

## API

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/ingest` | `{"timestamp": <unix seconds|milliseconds|RFC3339|omitted>, "cpu": 0..100, "rps": 0..1e9}`; синхронно возвращает результат детектора |
| GET | `/analyze` | rolling average, текущий RPS, прогноз, статистика окна, последние 20 аномалий, состояние Redis, uptime |
| GET | `/metrics` | Prometheus-метрики |
| GET | `/healthz`, `/readyz` | liveness/readiness; HTTP 200 даже в degraded-режиме |
| GET | `/debug/pprof/*` | pprof на отдельном порту 6060 (не публикуется через Service) |

Пример:

```bash
curl -s -X POST localhost:8080/ingest -H 'Content-Type: application/json' \
  -d '{"timestamp":1710000000,"cpu":42,"rps":1010}'
curl -s localhost:8080/analyze
curl -s localhost:8080/metrics | grep -E '^(http_requests_total|request_duration_seconds|anomalies_total|anomaly_rate|current_rps|rolling_avg)'
```

Конфигурация — переменные окружения (значения по умолчанию): `PORT=8080`,
`WINDOW_SIZE=50`, `Z_THRESHOLD=2.0`, `MIN_SAMPLES=10`, `REDIS_ADDR=localhost:6379`,
`REDIS_PASSWORD`, `REDIS_DB=0`, `CACHE_EVENTS=50`, `CACHE_TTL=1h`, `LOG_INTERVAL=10s`,
`SHUTDOWN_TIMEOUT=10s`, `PPROF_ENABLED=true`, `PPROF_ADDR=:6060`, `INSTANCE`, `VERSION`.
`REDIS_ADDR=""` отключает кэш.

### Семантика аналитики

* Кольцевой буфер хранит последние **50** значений RPS. Rolling average — среднее по окну,
  **включая** новое событие; `forecast_next` — это rolling average (прогноз следующего RPS).
* Для каждого нового события z-score считается по **предыдущему** окну (до 50 наблюдений):
  `z = (x − μ) / σ`, `σ` — выборочное стандартное отклонение (n−1), `|z| > 2.0` — аномалия.
  Это не даёт одному выбросу одновременно «сдетектироваться» и замаскироваться за счёт
  раздутого σ. Первые 10 событий — прогрев, аномалии не эмитятся. При постоянном окне и
  отличном от него значении используется конечный z=1000 (чтобы JSON оставался валидным).
* `anomaly_rate` — доля аномальных событий в текущем окне (0..1); `anomalies_total` —
  счётчик. Алерт использует `sum(rate(anomalies_total[1m])) * 60 > 5` — «>5 аномалий/мин»
  усреднённо за минуту, `for: 30s`.
* Оценка качества (`go run ./cmd/eval` и тест): синтетический ряд 5000 точек (база 1000 RPS,
  медленная синусоида ±45, быстрая ±8, гауссов шум σ=18, без инъекций аномалий);
  accuracy = 100%·(1−MAPE), within10 = доля ошибок ≤10%, FP — доля ложных срабатываний
  детектора на «чистом» ряде после прогрева. Получено: **accuracy 98,28%**, within10 100%,
  **FP 7,68%** (380 из 4950), MAPE 1,72%. Отдельный тест с инъекциями (19 аномалий) даёт
  recall 100%. Тесты также проверяют кольцевой буфер, z-score, граничные случаи и API.

## Go-сервис: состав

```
cmd/service/main.go          HTTP-сервер, pprof, graceful shutdown, slog JSON
cmd/eval/main.go             офлайн-бенчмарк точности/FP
internal/analytics/          RingBuffer, Detector (z-score), Evaluation
internal/api/                ServeMux, валидация, JSON-ошибки, Prometheus-middleware
internal/cache/              go-redis v9: ping, pipeline, LTRIM, TTL, healthy-флаг
internal/config/             env-конфиг и валидация
internal/metrics/            http_requests_total, request_duration_seconds, anomalies_total, anomaly_rate, current_rps, rolling_avg (+redis_up, cache_*)
internal/service/            канал ingest, воркер, cache writer, периодический логгер, Close()
```

* HTTP-сервер: `ReadHeaderTimeout=2s`, `ReadTimeout=5s`, `WriteTimeout=10s`,
  `IdleTimeout=60s`; тело запроса ≤1 МБ; неизвестные поля, NaN/Inf, неверные диапазоны и
  несколько JSON-объектов отклоняются с 400; `Content-Type` не `application/json` → 415.
* Очередь переполнена → 503 + `Retry-After` (backpressure вместо роста памяти).
* `go test ./...`, `go vet ./...`, `gofmt` — зелёные; 413 строк тестов. Запуск:
  `go test -v ./...`; evidence: `evidence/go/`.

## Контейнеризация

`Dockerfile`: `golang:1.25-alpine` (сборка, `CGO_ENABLED=0`, `-trimpath -s -w`) →
`gcr.io/distroless/static-debian12:nonroot`; запуск от UID 65532, read-only rootfs,
`allowPrivilegeEscalation=false`, capabilities drop ALL. Образ **20,6 МБ** по `docker images`.
Локальный smoke с Redis (`compose.yaml`) прошёл: 30 baseline + spike, `anomaly=true`,
z≈244,8, Redis `LLEN=31`, TTL≈3600, `/healthz` ok, корректное завершение по SIGTERM.
Evidence: `evidence/docker/` (build/smoke/redis-cache/service.log).

```bash
docker build -t go-service:local --build-arg VERSION=1.0.0 .
docker compose up -d --no-build
node scripts/smoke-local.mjs --base http://127.0.0.1:18080 --out evidence/docker
docker compose stop go-service && docker compose logs go-service
docker compose down
```

## Kubernetes

Файлы: `deploy/k8s/` (namespace, configmap, secrets, Deployment+Service+PDB, HPA, Ingress,
kind-config, monitoring configmaps), `deploy/helm-values/` (ingress-nginx, metrics-server,
bitnami/redis, prometheus, grafana), `deploy/monitoring/` (дашборды и datasource).

* **Deployment go-service**: 2 реплики, rolling update `maxUnavailable=0`, probes `/healthz`
  (startup/readiness/liveness), requests 20m CPU / 64Mi, limits 500m / 256Mi,
  `GOMEMLIMIT=180MiB`, `GOMAXPROCS=2`, non-root/read-only/distroless, PDB `minAvailable=1`.
  Requests CPU 20m выбраны осознанно: при цели HPA 70% это 14m на pod, поэтому нагрузка
  ~1,7–1,85 тыс. RPS доводит HPA до max=5 на однонодовом lab-кластере (в проде request
  нужно подбирать по профилю).
* **Redis**: `bitnami/redis` 28.3.20, standalone, auth включён, пароль из Secret
  `redis-auth` (dev-only), persistence выключена, maxmemory 128mb/allkeys-lru.
* **HPA**: `autoscaling/v2`, CPU averageUtilization 70, min 2, max 5, scaleUp 100%/30s или
  +2 pod/30s, scaleDown stabilization 300s.
* **Ingress**: NGINX `ingressClassName: nginx`, пути `/ingest`, `/analyze`, `/metrics`,
  `/healthz`, `/readyz`; Service NodePort 30080→host 8080 (Kind) или проброс 8080→30080
  (K3s). В проде `/metrics` стоит закрыть авторизацией/NetworkPolicy — в учебном задании
  он намеренно опубликован.
* **Metrics-server** 0.9.0 с `--kubelet-insecure-tls`; HPA получает CPU.
* **Prometheus** 31.3.1 (Prometheus 3.17.0), Alertmanager subchart 0.35.1; scrape только
  `go-service` (kubernetes_sd endpoints, namespace highload, service go-service, port http)
  и самого Prometheus; kube-state-metrics/node-exporter/pushgateway отключены для экономии.
  Правило `HighAnomalyRate`; retention 6h, без PV (lab). Alertmanager static target.
* **Grafana** 10.5.15 (Grafana 12.3.1), анонимный Viewer для дашбордов, admin-пароль из
  Secret `grafana-admin`; дашборды и datasource — через ConfigMap и k8s-sidecar.
  3 дашборда: RPS & Replicas, Latency, Anomalies & Alerts (`deploy/monitoring/dashboards/`).

Фактическое состояние:

```
$ kubectl get hpa,pods -n highload
... hpa/go-service ... cpu: 6%/70%   MINPODS=2 MAXPODS=5 REPLICAS=5
... go-service-... 5 pod'ов Running, 0 рестартов; redis-master-0 Running
```

### Как воспроизвести

#### Вариант A. K3s в Docker (так выполнялось здесь)

```powershell
# из корня репозитория; Docker Desktop должен быть запущен
powershell -ExecutionPolicy Bypass -File scripts\start-k3s.ps1
# создаёт контейнер highload-k3s (API 6443, 8080→30080), kubeconfig в tools\kubeconfig-k3s\config,
# собирает go-service:local и импортирует его в containerd K3s
powershell -ExecutionPolicy Bypass -File scripts\install-platform.ps1
# namespace/секреты/ConfigMap, ingress-nginx, metrics-server, redis, prometheus, grafana, приложение
```

Проверка и мониторинг:

```powershell
$env:KUBECONFIG = "$PWD\tools\kubeconfig-k3s\config"
$env:PATH = "$PWD\tools;$env:PATH"    # kubectl 1.37, helm, kind и т.д. лежат в tools/ (не коммитятся)
kubectl get all -n highload
kubectl get hpa -n highload
kubectl port-forward -n monitoring svc/grafana 3000:80
kubectl port-forward -n monitoring svc/prometheus-server 9090:80
kubectl port-forward -n monitoring svc/prometheus-alertmanager 9093:9093
node scripts\verify-monitoring.mjs --prom http://127.0.0.1:9090 --alertmanager http://127.0.0.1:9093 `
  --grafana http://127.0.0.1:3000 --grafana-user admin --grafana-password '<из secret grafana-admin>' `
  --out evidence\monitoring
```

#### Вариант B. Kind (рекомендуется на обычной машине)

```bash
kind create cluster --name highload --config deploy/k8s/kind-config.yaml
docker build -t go-service:local --build-arg VERSION=1.0.0 .
kind load docker-image go-service:local --name highload
kubectl config use-context kind-highload
make platform     # применяет namespaces/secrets/ConfigMap и ставит все Helm-релизы
make deploy       # применяет Deployment/Service/PDB/HPA/Ingress и ждёт rollout
# Ingress: http://localhost:8080 (kind-config пробрасывает 8080 -> node:30080)
```

`make platform` требует `helm`, `kubectl`, доступ в интернет для образов/чартов.
Kind-путь в ходе этой работы не запускался (вложенный `docker` получил permission denied);
он подготовлен по тем же проверенным values/манифестам. Minikube-вариант: `minikube start
--driver=docker --cpus=4 --memory=7g`, `minikube image load go-service:local`, те же
`kubectl apply`/`helm upgrade`, а для доступа к Ingress — `kubectl port-forward -n
ingress-nginx svc/ingress-nginx-controller 8080:80` (NodePort в Minikube не проброшен).

#### Нагрузочный тест

```powershell
# 1) вернуть HPA к 2 репликам (после предыдущего теста)
powershell -ExecutionPolicy Bypass -File scripts\reset-hpa.ps1
# 2) финальный 5-минутный прогон: master + 2 worker pod'а, 150 users, 90% ingest / 10% analyze
powershell -ExecutionPolicy Bypass -File scripts\run-loadtest-k8s.ps1 `
  -Tag final -MasterManifest loadtest\k8s\locust-master-final.yaml -RunSeconds 300 `
  -ResultPrefix final -Cleanup
```

Скрипт сам поднимает ConfigMap с `locustfile.py`, worker Deployment (2 реплики), master Pod
с master+results sidecar, локальный monitor HPA/pod'ов (CSV каждые 5 с), копирует CSV/HTML
и делает cleanup. Результаты финального прогона — `evidence/loadtest/final-k8s/`.
Для сравнения: локальный запуск с хоста (`scripts\run-loadtest.ps1`) дал 1420 RPS, но
p95 110–290 мс из-за Docker Desktop port-mapping/клиентского CPU; серверный p95 при этом
<1 мс. Перенос генератора внутрь кластера (2 воркера) дал p95 16 мс и 1854,79 RPS.

Методика и все цифры: `docs/loadtest.md`, `evidence/loadtest/final-summary.md`.

#### Очистка

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1          # остановить контейнер K3s
powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1 -Remove  # удалить контейнер и volume
```

`kubectl delete` для временных Locust-ресурсов уже выполнен (`-Cleanup`); namespace
`loadtest` остаётся пустым (удобно для повторного запуска). Локальные тестовые
контейнеры `highload-redis`/`highload-service` удалены после smoke.

## Трудности и решения (кратко)

1. **Kind/Minikube не стартуют в используемой среде** (вложенный `docker` → permission
   denied; Minikube не может писать в `~/.minikube` и вызвать `docker version`). Решение:
   K3s в Docker-контейнере с пробросом API/NodePort; Kind-конфиг и Makefile сохранены для
   обычной машины. Логи — в `evidence/k8s/kind-create.log`, `minikube-create.log`.
2. **Локальный Locust через Docker Desktop давал p95 110–290 мс**, хотя серверный p95
   <1 мс и ingress не упирался в CPU. Решение: перенести генератор в кластер (2 worker'а
   + master) и измерять через Ingress Service. Итог: p95 16 мс, 1854,79 RPS.
3. **`kubectl cp` на Windows** не принимает абсолютный путь `C:\...` (двоеточие
   воспринимается как remote-спецификация). Решение: относительные пути в `run-loadtest-k8s.ps1`.
4. **Первый pod-smoke** ожидал 31 sample, получил 32: до этого ingress-smoke отправил один
   `POST /ingest` в тот же pod. Pod'ы перезапущены, smoke повторён на чистом pod; попытка
   сохранена в `evidence/k8s/attempts/`.
5. **Redis-образ bitnami:latest** — rolling tag; для прода нужно закрепить digest/тег.
   В lab использован `latest`, т.к. у Bitnami изменилась публикация тегов; предупреждение
   Helm сохранено в `evidence/k8s/03-redis-install.log`.
6. **Prometheus/Alertmanager без PV** — данные теряются при рестарте pod'а; для прода
   включить persistence/retention. Секреты в репозитории — dev-only; заменить на
   Sealed Secrets/External Secrets.
7. **HPA request 20m** занижен намеренно, чтобы показать масштабирование 2→5 на
   однонодовом lab-кластере; в проде request/limit подбираются по CPU-профилю.
8. **QEMU/VM и Internet** не понадобились; скачивание инструментов шло через Node fetch,
   т.к. `curl.exe`/`Invoke-WebRequest` в используемой среде падали на Schannel.

## Структура репозитория

```
cmd/ internal/          Go-сервис и тесты
deploy/k8s/             Kubernetes-манифесты (Kind-конфиг, приложение, HPA, Ingress)
deploy/helm-values/     values для ingress-nginx, metrics-server, redis, prometheus, grafana
deploy/monitoring/      3 JSON-дашборда и datasource
loadtest/               locustfile.py, k8s-манифесты Locust, результаты локальных прогонов
scripts/                PowerShell-скрипты запуска/развёртывания/тестов, node-скрипты проверок
evidence/               все доказательства (go, docker, k8s, monitoring, loadtest, env)
report/                 отчёт по ГОСТ 7.32-2017 (DOCX/PDF), презентация (PPTX/PDF), assets
docs/                   архитектура, методика нагрузочного теста, чек-лист, platform-decision
tools/                  локальные toolchain-бинарники и кэши (в .gitignore, не коммитятся)
```

## Отчёт и презентация

* `report/report.docx` и `report/report.pdf` — 13 страниц, оформление по ГОСТ 7.32-2017:
  Times New Roman 12 пт, полуторный интервал, абзацный отступ 1,25 см, поля 30/15/20/20 мм,
  титульный лист, реферат, содержание, введение, три раздела, заключение, список источников
  и приложение. `report/report.md` — текстовая версия.
* `report/slides.pptx` — 13 слайдов (16:9, заметки докладчика), `report/slides.pdf` — PDF-версия.
* `docs/acceptance-checklist.md` — итоговый чек-лист по критериям с путями к доказательствам.
* `docs/loadtest.md` — методика, калибровки, до/после, ограничения.
* `docs/platform-decision.md` — почему K3s и как повторить на Kind/Minikube.
* `evidence/env/environment.txt` — окружение; `evidence/README.md` — карта артефактов.

## Ограничения

* Однонодовый lab-кластер; HPA масштабирует pod'ы на одном узле.
* Redis без persistence и Sentinel; Prometheus/Alertmanager без PV; Grafana без persistence.
* Ingress без TLS; `/metrics` опубликован (учебное требование).
* Пароли и dev-секреты лежат в `deploy/k8s/secrets.yaml` намеренно; это не продакшн.
* Kind/Minikube-путь в этой среде не проверен; фактически проверен K3s-путь.
* Нагрузочный профиль синтетический: 2% инъекций аномалий, чтобы проверить детектор и
  алерт; в реальном трафике частота аномалий будет другой.
* Latency в отчёте разделена на end-to-end (Locust, через Ingress) и серверную
  (Prometheus histogram), чтобы не смешивать разные измерения.
