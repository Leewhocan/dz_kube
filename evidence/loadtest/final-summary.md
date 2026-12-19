# Итоги финального нагрузочного теста (5 минут)

- Дата/время UTC: 2026-12-19 13:52:18–13:57:18 (МСК 16:52:18–16:57:18)
- Нагрузка: Locust 2.48.0, распределённый запуск: master + 2 worker pod'а в namespace `loadtest`, 150 пользователей, spawn-rate 20/с, pacing 0.08 с.
- Цель: NGINX Ingress Service (`ingress-nginx-controller.ingress-nginx.svc.cluster.local`), 90% POST /ingest и 10% GET /analyze.
- Всего запросов: **556,410**, ошибок: **0** (0.0%).
- RPS (Locust, агрегат): **1854.79** (ingest 1669.28, analyze 185.51).
- Латентность Locust (end-to-end): median **10 мс**, p95 **16 мс**, p99 **21 мс**; ingest p95 16 мс, analyze p95 16 мс.
- Латентность на сервере (Prometheus `request_duration_seconds`, 13:52:30–13:57:00 UTC): p50 **0.500 мс**, p95 **0.950 мс**, p99 **0.990 мс**.
- HPA: старт с **2** pod'ов; первые 4 готовых pod'а — 2026-12-19T16:52:36.782+03:00; первые 5 готовых — 2026-12-19T16:53:06.789+03:00; пик — **5** pod'ов; пиковая CPU-утилизация относительно request — **513%** при цели 70%; HPA упёрся в maxReplicas=5.
- Аномалии: в среднем **1840/мин** в окне нагрузки (инжектировано ~2% spike-событий для проверки детектора и алерта). Alert `HighAnomalyRate` (порог 5/мин, for 30s) — состояние **firing**; Alertmanager получил алерт: [{"alertname": "HighAnomalyRate", "state": "active", "startsAt": "2026-12-19T13:52:51.381Z", "endsAt": "2026-12-19T14:01:51.381Z"}].
- Рестартов/OOM: в `final-k8s/pods.txt` и событиях — 0 рестартов go-service за тест; PodDisruptionBudget minAvailable=1.

Подробности: `final-k8s/` (сырые CSV/HTML/логи), `final-prometheus-range.json`, `final-prometheus-summary.json`, `final-summary.json`.
