# Скриншоты Grafana (PNG)

Сняты через встроенный браузер DSH из работающего Grafana 12.3.1 (port-forward
`svc/grafana 3000:80`), анонимный Viewer, режим kiosk. Временной диапазон на всех
трёх дашбордах: 2026-12-19 16:52:30–16:57:00 MSK (период финального нагрузочного
теста после выхода на режим).

| Файл | Дашборд (UID) | Что видно |
|---|---|---|
| grafana-rps-final.png | Highload Go - RPS & Replicas (highload-rps) | 5 реплик, 1.88K req/s, 101K ingest events/min, 0 ошибок 5xx, рост реплик 2→5 |
| grafana-latency-final.png | Highload Go - Latency (highload-latency) | p95 0.95 ms, p99 0.99 ms (серверная гистограмма) |
| grafana-anomalies-final.png | Highload Go - Anomalies & Alerts (highload-anomalies) | 2.00K аномалий/мин, статус алерта FIRING, anomaly rate 0.8%, 11.5K аномалий |

Скриншоты сделаны 2026-12-19 около 16:59 MSK. URL для повторного открытия:
`http://127.0.0.1:3000/d/<uid>/<slug>?from=1797688350000&to=1797688620000&kiosk`.
