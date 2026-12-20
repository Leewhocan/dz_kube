# Карта доказательств (evidence)

Все артефакты получены на реальных запусках 19.12.2026. Крупные toolchain-бинарники
(`tools/`), Python-зависимости Locust (`loadtest/pydeps/`) и Kubernetes-конфиг с
сертификатами (`tools/kubeconfig-k3s/`) намеренно не коммитятся.

## env/

* `environment.txt` — ОС, CPU/RAM, версии Go, Docker, kubectl, helm, kind, minikube,
  kubeconform, Python/Locust, сетевые ограничения, `make/pandoc/LibreOffice` отсутствуют.
* `platform-decision.md` — копия `docs/platform-decision.md` (Kind/Minikube → K3s).

## go/

* `go-test.txt` — полный вывод `go test -v -count=1 ./...` (PASS).
* `go-vet.txt`, `go-build.txt`, `gofmt.txt` — статические проверки.
* `line-count.txt` — 1 714 строк исходников и 413 строк тестов.
* `synthetic-eval.json` — accuracy 98,28%, within10 100%, FP 7,68%, MAPE 1,72%.
* `local-smoke.log`, `smoke-summary.json`, `analyze.json`, `healthz.json`, `metrics.txt`,
  `ingest-baseline.json`, `ingest-spike.json` — первый smoke (без Redis, degraded-режим).
* `degraded-mode/` — сохранённая копия degraded-прогона (Redis недоступен): health=degraded,
  cache.enabled=true, cache.healthy=false; демонстрирует graceful degradation.
* В `evidence/docker/` — smoke уже с Redis (health=ok, cache.healthy=true).

## docker/

* `docker-build.log` — сборка образа.
* `docker-images.txt`, `docker-image-inspect.json` — размер 20,6 МБ по `docker images`.
* `smoke-summary.json`, `analyze.json`, `ingest-spike.json`, `healthz.json`, `metrics.txt` —
  smoke с Redis 7.
* `redis-cache.txt` — LLEN=31, GET/TTL `highload:analysis`, последние 3 события.
* `service.log` — JSON-логи go-service, включая `shutdown signal received` и `service stopped`.
* `compose-up.log`, `compose-stop.log`, `compose-down.log`, `compose-ps.txt`,
  `docker-stats.txt`, `containers-after-cleanup.txt` — запуск/остановка/очистка.
* `docker-image-inspect.json` содержит поле `.Size` (4,8 МБ — сжатый слой); для критерия
  «<300 МБ» используем отображаемый `docker images` размер 20,6 МБ (несжатые слои).

## k8s/

* `kind-create.log`, `kind-load-image.log`, `kind-clusters-before.txt` — неудачная попытка
  Kind (permission denied к docker pipe).
* `minikube-create.log` — неудачная попытка Minikube (то же ограничение).
* `k3s-run.log`, `k3s-image-import.log`, `k3s-images.txt`, `k3s-docker-ps.txt`,
  `k3s-startup.log`, `k3s-startup-failure.log` (если есть) — K3s-кластер и импорт образа.
* `00-apply-namespaces-secrets-configmaps.log`, `01-ingress-nginx-install.log`,
  `02-metrics-server-install.log`, `03-redis-install.log`, `04-prometheus-install.log`,
  `05-grafana-install.log`, `06-apply-app.log` — установка.
* `07-get-all-highload.txt`, `events-highload.txt`, `ingress.txt`, `hpa-describe.txt`,
  `hpa-get.txt`, `ingressclass.txt`, `metrics-apiservice.txt`, `metrics-top-nodes.txt`,
  `nodes.txt`, `kubectl-version.txt`, `helm-list.txt` — состояние на этапе развёртывания.
* `ingress-smoke-summary.json` (+ `ingress-*.json`, `ingress-smoke.stdout.txt`) — проверка
  Ingress: /healthz, /ingest, /analyze, /metrics, /readyz = 200, cache healthy.
* `smoke-summary.json`, `pod-smoke.stdout.txt`, `ingest-baseline.json`, `ingest-spike.json`,
  `analyze.json`, `healthz.json`, `metrics.txt` — полный smoke через port-forward к одному pod.
* `attempts/pod-smoke-attempt1.json` — первая попытка (32 sample вместо 31) и README с
  объяснением; попытка сохранена для прозрачности.
* `final-state/` — финальный снимок: `all-*.txt`, `hpa.yaml`, `hpa-describe.txt`,
  `ingress.yaml`, `deployment-go-service.yaml`, `top-pods.txt`, `service-logs-tail.txt`,
  `helm-list.txt`, events. HPA в этот момент — 5 реплик (после теста).
* `helm-values-live/*.yaml` — фактические values Helm-релизов (совпадают с
  `deploy/helm-values/`).

## monitoring/

* `prometheus-targets.json` — активные таргеты (preload: 2 go-service; финальные
  `final-summary`/Prometheus range показывают до 5 реплик).
* `prometheus-rules.json`, `prometheus-rules-final.json` — правило HighAnomalyRate
  загружено (state firing в финале).
* `prometheus-alertmanagers.json`, `prometheus-alerts-final.json`,
  `alertmanager-status.json`, `alertmanager-alerts-final.json` — discovery и доставка
  алерта; Alertmanager active, startsAt 13:52:51 UTC.
* `query-up.json`, `query-alerts.json`, `final-*` (в loadtest) — PromQL-проверки.
* `grafana-health.json`, `grafana-datasources.json`, `grafana-search.json`,
  `grafana-dashboard-highload-*.json`, `grafana-datasource-proxy-query.json` — datasource
  и три провижиненных дашборда.
* `monitoring-summary.json`, `verify-monitoring.stdout.txt` — сводка проверки.
* `grafana-rps-final.png`, `grafana-latency-final.png`, `grafana-anomalies-final.png` —
  PNG-рисунки (1280×486), сняты из Grafana; см. `screenshots.md`.
* `preload/` — копия monitoring-артефактов до нагрузочного теста (2 реплики).

## loadtest/

* `calibrate*`, `ingressprobe*`, `distributed-before*` — калибровки локального Locust
  (хост → Docker Desktop → K3s): RPS/p95, HPA/pod monitor, Prometheus-метрики, логи.
* `calibrate-k8s/` — первый in-cluster прогон (120 users, 1 мин, 2 worker):
  `calibrate_stats.csv`, `calibrate.html`, `hpa-monitor.csv`, логи, `run.txt`.
* **`final-k8s/`** — финальный 5-минутный прогон (150 users, 2 worker):
  `final_stats.csv`, `final_stats_history.csv`, `final.html`, `final_exceptions.csv`,
  `final_failures.csv`, `locust-master.log`, `locust-workers.log`, `hpa-monitor.csv`,
  `hpa-describe.txt`, `pods.txt`, `pods.json`, `events.txt`, `service-logs.txt`,
  `loadtest-resources.txt`, `resources-after-cleanup.txt`, `run.txt`.
* `final-summary.json`, `final-summary.md`, `final-locust-aggregate.csv` — вычисленная
  сводка (1854,79 RPS, p95 16 мс, 0 ошибок, HPA 2→5, алерт firing).
* `final-prometheus-range.json`, `final-prometheus-summary.json` — range-запросы
  Prometheus за период теста; серверный p95 0,950 мс.
* `final-k8s/` получен скриптом `scripts/run-loadtest-k8s.ps1`; после прогона временные
  ресурсы Locust удалены (`-Cleanup`), namespace `loadtest` оставлен пустым.

## report/

* `report/report.docx`, `report/report.pdf` — отчёт по ГОСТ 7.32-2017 (13 страниц),
  `report/report.md` — текстовая версия; `report/assets/architecture.png` — схема;
  `report/toc-pages.json`, `report/toc-entries.json`, `report/meta.json` — данные для
  статического содержания.
* `report/slides.pptx` — 13 слайдов, `report/slides.pdf` — PDF-версия, `report/slides.md` — план слайдов.
* `evidence/report/gost-check.txt` — проверка ГОСТ-оформления; `evidence/report/structure-check.txt`
  — структурная проверка файлов.

## Ограничения доказательств

* Prometheus/Alertmanager без PV: после рестарта pod'ов история метрик и алертов теряется.
* Рисунки Grafana получены из работающей Grafana; PNG имеют размер 1280×486.
* В `docker-image-inspect.json` поле `.Size` отличается от `docker images` (сжатые слои);
  для критерия размера используем `docker images` — 20,6 МБ.
* Kind/Minikube-путь в ходе этой работы не проверен; фактические материалы Kubernetes
  относятся к K3s v1.37.4+k3s1. См. `docs/platform-decision.md`.
