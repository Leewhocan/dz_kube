# План презентации (13 слайдов)

1. **Титул** — Высоконагруженный Go-сервис с онлайн-аналитикой аномалий. 1 854,79 RPS,
   p95 16 мс, 0 ошибок, HPA 2→5.
2. **Цель и критерии приёмки** — 8 критериев и итоговые цифры.
3. **Архитектура** — Locust → NGINX Ingress → go-service → Redis/Prometheus;
   Prometheus → Alertmanager; Grafana → Prometheus.
4. **Go-сервис** — API, аналитика, конкурентность, надёжность и метрики.
5. **Качество модели** — accuracy 98,28%, FP 7,68%, recall 100%, 4 950 точек.
6. **Docker** — 20,6 МБ из 300 МБ, distroless, non-root, smoke, SIGTERM.
7. **Kubernetes** — K3s-кластер, Deployment 2, HPA 2..5, Redis Helm, Ingress, KSM.
8. **HPA** — график 2→4→5, +18 с / +48 с, CPU 396–513% от request, упор в max=5.
9. **Мониторинг** — Prometheus 3.17/5 таргетов, Grafana 3 дашборда, алерт HighAnomalyRate.
10. **Нагрузочный тест** — 556 410 запросов, 1 854,79 RPS, p95 16 мс, p99 21 мс; сравнение
    с локальным Locust (110–290 мс) и серверный p95 0,95 мс.
11. **Аномалии и алертинг** — 2% инъекций, ~1 840/мин, firing, Alertmanager active.
12. **Трудности и решения** — Kind/Minikube → K3s, локальный Locust → in-cluster,
    kubectl cp, sample 32, HPA unknown, dev-секреты.
13. **Выводы** — 5 тезисов, ссылки на репозиторий, отчёт и docs.

Файл: `report/slides.pptx` (16:9, 13 слайдов, заметки докладчика у всех слайдов).
Скриншоты: `evidence/monitoring/grafana-rps-final.png`,
`grafana-latency-final.png`, `grafana-anomalies-final.png`.
