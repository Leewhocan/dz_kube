# Нагрузочное тестирование

## Итог

| Метрика | Значение |
|---|---|
| Инструмент | Locust 2.48.0, распределённый: 1 master + 2 worker pod'а (namespace `loadtest`), 150 users, spawn 20/с, pacing 0.08 с |
| Сценарий | 90% `POST /ingest`, 10% `GET /analyze`; 2% ingest-событий — инжектированные spike-аномалии (×2,2–3,2) |
| Цель | `http://ingress-nginx-controller.ingress-nginx.svc.cluster.local` (NGINX Ingress) |
| Длительность | 300 с (13:52:18–13:57:18 UTC / 16:52:18–16:57:18 MSK) |
| Запросов | **556 410**, ошибок **0** (0,00%) |
| RPS (Locust) | **1 854,79** всего; ingest **1 669,28**; analyze **185,51** |
| Латентность Locust (end-to-end) | median **10 мс**, p95 **16 мс**, p99 **21 мс**, max 74 мс |
| Латентность сервера (Prometheus histogram) | p50 **0,500 мс**, p95 **0,950 мс**, p99 **0,990 мс** |
| HPA | 2 → 4 pod'а к 16:52:36, 2 → 4 → 5 к 16:53:06; пик 5; CPU 396–513% от request (цель 70%), упор в max=5 |
| Аномалии | ~1 840/мин в среднем (инжекция ~2% + сопутствующие drop-срабатывания) |
| Алерт | `HighAnomalyRate` → firing; Alertmanager получил алерт (`state=active`, startsAt 13:52:51 UTC) |
| Рестарты/OOM | 0 рестартов go-service за тест |

Сырые данные: `evidence/loadtest/final-k8s/` (`final_stats.csv`, `final_stats_history.csv`,
`final.html`, `locust-master.log`, `hpa-monitor.csv`, `pods.txt`, `events.txt`, ...).
Сводка: `evidence/loadtest/final-summary.md` / `.json`; графики Prometheus:
`final-prometheus-range.json`, `final-prometheus-summary.json`.

## Методика

1. **HPA reset.** Перед финальным прогоном HPA удалён, Deployment отмасштабирован до 2,
   HPA применён заново. Стартовое состояние: 2 pod'а, CPU 7%.
2. **Изоляция нагрузки.** Локальный Locust с хоста через Docker Desktop port-mapping
   показал p95 110–290 мс при серверном p95 <1 мс (см. «Калибровки»). Поэтому генератор
   перенесён в кластер: worker Deployment (2 реплики, по 2 CPU limit), master Pod с
   `--expect-workers 2`, `--run-time 5m`, `--csv-full-history`, `--html`.
3. **Мониторинг.** Локальный `monitor-loadtest.ps1` каждые 5 с снимает HPA (current/desired,
   CPU %), готовые pod'ы, рестарты, `kubectl top` для go-service и ingress-nginx.
   Grafana/Prometheus пишут историю; после теста диапазонными запросами сняты RPS,
   server-side latency, аномалии, реплики и `ALERTS`.
4. **Проверка алерта.** Правило `sum(rate(anomalies_total[1m])) * 60 > 5`, `for: 30s`.
   В финальном окне Prometheus `ALERTS{alertname="HighAnomalyRate"}` = firing, Alertmanager
   `/api/v2/alerts` содержит active-алерт.
5. **Сбор артефактов.** `scripts/run-loadtest-k8s.ps1` копирует CSV/HTML через results
   sidecar (busybox) относительными путями (особенность kubectl cp на Windows) и удаляет
   временные ресурсы.

## Калибровки и оптимизация latency

| Прогон | Генератор | Users | Время | RPS | p95 end-to-end | Комментарий |
|---|---|---|---|---|---|---|
| `calibrate` | Locust на хосте (1 процесс) | 150 | 1 мин | 1 420,19 | 110 мс | HPA 2→4→5; серверный p95 ~0,96 мс |
| `ingressprobe` | Locust на хосте (1 процесс) | 150 | 40 с | 760,80 | 290 мс | Нестабильно; ingress CPU 86–134m, не bottleneck |
| `distributed-before` | Locust master + 2 worker на хосте | 150 | 1 мин | 862,09 | 240 мс | Клиентский CPU/локальная сеть; сервер быстрый |
| `calibrate-k8s` | Locust in-cluster, 2 worker | 120 | 1 мин | 1 438,36 | 14 мс | HPA уже на 5; p99 17 мс |
| **final-k8s** | **Locust in-cluster, 2 worker** | **150** | **5 мин** | **1 854,79** | **16 мс** | HPA 2→5; 0 ошибок |

Вывод: узкое место первых прогонов — не Go-сервис и не ingress-nginx, а путь
Windows→Docker Desktop→K3s и CPU локального Locust. Это подтверждается серверной
гистограммой (<1 мс p95) и низким CPU ingress. Перенос генератора в кластер убрал
артефакт и дал p95 16 мс. Профилирование pprof не потребовалось для достижения SLO;
серверная latency уже на порядок ниже 50 мс. Локальные прогоны оставлены в evidence как
«до» и как воспроизводимый fallback.

## Почему p95 такой низкий в кластере

* Go-сервис не делает сетевых вызовов в hot path: Redis-запись асинхронная, ответ
  формируется после обработки в памяти.
* Один воркер-горутина обрабатывает события последовательно без блокировок на I/O;
  JSON-декодирование и Prometheus-инструментация занимают микросекунды.
* Locust worker'ы в кластере общаются с ingress по pod-сети, без Windows/Docker
  port-mapping и без конкуренции за один CPU хоста.
* Ingress-контроллер не упирается в CPU: при 1,85 тыс. RPS он использовал ~240m
  (по `kubectl top`), limit 1 CPU.

## Воспроизведение

```powershell
powershell -ExecutionPolicy Bypass -File scripts\reset-hpa.ps1
powershell -ExecutionPolicy Bypass -File scripts\run-loadtest-k8s.ps1 `
  -Tag final -MasterManifest loadtest\k8s\locust-master-final.yaml `
  -RunSeconds 300 -ResultPrefix final -Cleanup
```

Перед запуском нужен доступный кластер (K3s-путь: `scripts\start-k3s.ps1` +
`scripts\install-platform.ps1`; для Kind — README, вариант B). KUBECONFIG скрипты берут
из `tools\kubeconfig-k3s\config`, если переменная не задана. Локальный fallback:
`scripts\run-loadtest.ps1` (требует Python с Locust; см. комментарий в шапке).

## Ограничения методики

* Синтетический трафик; 2% spike-инъекций нужны для проверки детектора и алерта.
* Однонодовый кластер; HPA масштабирует pod'ы на одном узле, сетевые/дисковые
  ограничения реального кластера не воспроизводятся.
* `/analyze` составляет 10% нагрузки; его p95 (16 мс) совпал с ingest.
* HPA-request 20m занижен для демонстрации масштабирования; при продакшн-профиле
  число реплик и CPU% будут другими.
* Prometheus scrape interval 5 с; range-запросы усреднены по окну 1 мин, поэтому RPS в
  Prometheus (1 705 в среднем) немного отличается от Locust (1 855) — разные окна и
  момент окончания нагрузки.
