# Архитектура

## Компоненты

| Компонент | Где | Роль |
|---|---|---|
| `go-service` | namespace `highload`, Deployment, 2–5 pod'ов | HTTP API, онлайн-аналитика, Prometheus-метрики, pprof |
| Redis | namespace `highload`, StatefulSet `redis-master-0` (Helm `bitnami/redis` 28.3.20) | кэш последних 50 событий + агрегат, TTL 1 ч |
| NGINX Ingress | namespace `ingress-nginx`, Helm 4.15.1 | маршрутизация `/ingest`, `/analyze`, `/metrics`, `/healthz`, `/readyz` |
| metrics-server | `kube-system`, Helm 3.14.0 | CPU-метрики для HPA |
| Prometheus | `monitoring`, Helm 31.3.1 (Prometheus 3.17.0) | scrape `go-service` каждые 5 с, правила алертов |
| Alertmanager | `monitoring`, subchart 0.35.1 | маршрутизация алерта `HighAnomalyRate` |
| Grafana | `monitoring`, Helm 10.5.15 (12.3.1) | 3 провижиненных дашборда, datasource Prometheus |
| Locust | namespace `loadtest` (на время теста) | master + 2 worker pod'а, 150 users, 5 минут |

## Поток ingest

```text
POST /ingest
  -> net/http (лимит тела 1 МБ, DisallowUnknownFields, валидация)
  -> api.Server -> service.Ingest(ctx, evt)
  -> buffered channel ingestCh (16 384)
  -> goroutine workerLoop:
       detector.Process(evt)
         - rolling average и z-score по ПРЕДЫДУЩЕМУ окну (до 50 значений)
         - anomaly, если |z| > 2.0 и накоплено >= 10 наблюдений
         - кольцевой буфер RPS, кольцевой буфер флагов аномалий
         - статистика окна (mean, std, min, max, p50, p95)
       metrics: ingest_events_total, current_rps, rolling_avg, anomaly_rate, anomalies_total
       cacheCh <- cache.Record (неблокирующе; переполнение -> cache_dropped_total)
       reply <- Result
  -> JSON-ответ (status=accepted, anomaly, z_score, rolling_avg, ...)
```

Параллельно:

* `cacheWriterLoop` копит записи 250 мс (до 512), пишет в Redis pipeline:
  `RPUSH highload:events <json>` для каждого события, один `LTRIM 0..49`, `EXPIRE 1h`,
  `SET highload:analysis <json> EX 1h`. Ошибки Redis не блокируют ingest; счётчик
  `redis_errors_total`, `redis_up=0`, health становится `degraded`, логируются с
  ограничением частоты.
* `loggerLoop` раз в 10 с пишет JSON-агрегат (rolling_avg, current_rps, samples,
  anomaly_rate, events_total, queue_len, cache_healthy, cache_dropped).
* pprof-сервер на `:6060` (отдельный mux, не входит в Service/Ingress).
* graceful shutdown: SIGTERM → `http.Server.Shutdown` → закрытие `stopCh` → воркер
  закрывает `cacheCh` → cache writer дописывает батч → закрывается Redis-клиент.

## Почему z-score по предыдущему окну

Если считать μ и σ по окну, **включающему** новое событие, один большой выброс частично
«съедает» свой z-score (σ растёт) и может пропустить следующие аномалии. Мы сравниваем
новое значение с окном из уже принятых до него наблюдений, затем добавляем его в окно.
Rolling average и `forecast_next` при этом считаются по окну **с** новым событием. Это
даёт корректный one-step-ahead прогноз и не маскирует выбросы.

## Почему такой API и такие метрики

Требование задания — ровно эти имена метрик: `http_requests_total`,
`request_duration_seconds`, `anomalies_total`, `anomaly_rate`, `current_rps`,
`rolling_avg`. Дополнительно: `ingest_events_total`, `redis_up`, `redis_errors_total`,
`cache_events_total`, `cache_dropped_total`, `go_service_build_info` и стандартные
Go/process-метрики. `route`-метка нормализована (`r.Pattern`), чтобы не плодить
кардинальность; `status` — код ответа. `/metrics` и `/healthz` тоже инструментированы.

## HPA и нагрузка

При 150 пользователях Locust в кластере сервис стабильно обрабатывал ~1,85 тыс. RPS;
на 5 pod'ах CPU составлял ~0,9–1,0 cores суммарно (≈100m на pod при request 20m, то есть
~430–513% от request), поэтому HPA упирался в `maxReplicas=5`. Это ожидаемо для lab:
цель 70% от 20m = 14m на pod, а фактическое потребление на pod выше. В продакшене
request следует выставлять по профилю (например, 100–250m), тогда HPA будет держать
целевые 70% при меньшем числе реплик. В отчёте это отмечено как осознанное решение.

## Отказоустойчивость и ограничения

* 2 реплики минимум, PDB `minAvailable=1`, rolling update `maxUnavailable=0`.
* Redis — единственная точка для кэша, но не для ingest: при его недоступности сервис
  продолжает работать в памяти (degraded). Данные кэша теряются при рестарте Redis
  (persistence отключена в lab).
* Prometheus/Alertmanager без PV — история теряется при рестарте pod'а; в lab хватает
  6-часового retention.
* Grafana без PV и с анонимным Viewer; admin-пароль в dev-Secret.
* Ingress без TLS; `/metrics` доступен снаружи по требованию задания. В продакшене —
  закрыть аутентификацией/NetworkPolicy.
