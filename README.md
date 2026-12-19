# Высоконагруженный Go-сервис с онлайн-аналитикой аномалий

Учебный проект: сервис на Go принимает телеметрию (`timestamp`, `cpu`, `rps`), считает
rolling average (окно 50), детектирует аномалии z-score (порог 2σ, окно 50), отдаёт
метрики Prometheus и разворачивается в Kubernetes с HPA, Ingress, Redis, Prometheus,
Grafana и Alertmanager.

> Статус: этапы 0–1 выполнены (Go-сервис, юнит-тесты, синтетическая оценка качества,
> локальный smoke-тест). Инструкции по Kubernetes, нагрузочному тесту и итоговые
> результаты будут добавлены после выполнения этапов 2–7; окончательная версия README
> формируется на этапе 6.

## Быстрый старт (локально)

```bash
# из корня репозитория
go mod download
go test ./...
go run ./cmd/service
# в другом терминале
curl -s -X POST localhost:8080/ingest -H 'Content-Type: application/json' \
  -d '{"timestamp":1710000000,"cpu":42,"rps":1010}'
curl -s localhost:8080/analyze
curl -s localhost:8080/metrics | head
```

Redis не обязателен: при недоступном Redis сервис работает в degraded-режиме
(`/healthz` → `"status":"degraded"`, метрика `redis_up=0`), а ингест продолжает
обрабатываться в памяти.

## Структура

```
cmd/service/            точка входа HTTP-сервиса
cmd/eval/               офлайн-бенчмарк точности прогноза и false positive rate
internal/analytics/     кольцевой буфер, rolling average, z-score, оценка качества
internal/api/           HTTP-обработчики, валидация, middleware, Prometheus
internal/cache/         Redis-клиент, батчевая запись, graceful degradation
internal/config/        конфигурация из переменных окружения
internal/metrics/       регистрация метрик Prometheus
internal/service/       воркер, канал, фоновый логгер, cache writer
deploy/                 Kubernetes-манифесты, Helm values, Grafana dashboards
loadtest/               Locust-сценарий и результаты
evidence/               логи, JSON, скриншоты, результаты нагрузочных тестов
report/                 отчёт и презентация
scripts/                вспомогательные скрипты (PowerShell) и smoke-тест
tools/                  локальные toolchain-бинарники (в .gitignore)
```

Подробности архитектуры, развёртывания, мониторинга, нагрузочного теста и отчёт будут
добавлены в этапах 2–6.
