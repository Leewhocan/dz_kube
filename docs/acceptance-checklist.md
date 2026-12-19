# Итоговый чек-лист по критериям приёмки

Проверка выполнена 19.12.2026 по сохранённым артефактам `evidence/` и итоговым
`report/report.docx`, `report/slides.pptx`. В исходном ТЗ не приведена разбивка баллов
7/21/22, поэтому баллы не выставлялись; ниже — соответствие каждому из 8 критериев.
Если преподаватель использует шкалу 7/21/22, сопоставьте её с блоками критериев
(базовый сервис/контейнер, Kubernetes/мониторинг, нагрузка/отчёт) — все они закрыты.

| № | Критерий | Статус | Доказательство |
|---|---|---|---|
| 1 | Go-сервис 200–300+ строк, ≥1000 RPS, rolling average (окно 50), z-score (2σ, окно 50), goroutines + channels | **выполнено** | 1 714 строк кода + 413 строк тестов (`evidence/go/line-count.txt`); канал + воркер (`internal/service/service.go`), кольцевой буфер и z-score (`internal/analytics/`); 1 854,79 RPS в финале (`evidence/loadtest/final-k8s/final_stats.csv`) |
| 2 | Точность прогноза >70%, false positive <10% на синтетике | **выполнено** | accuracy 98,28%, FP 7,68% (`evidence/go/synthetic-eval.json`); тест `TestSyntheticForecastAccuracyAndFalsePositives` PASS (`evidence/go/go-test.txt`) |
| 3 | Kubernetes: Deployment Go (2 реплики), Redis (Helm bitnami/redis), HPA CPU 70% min=2 max=5, Ingress NGINX для /metrics и /analyze, YAML без ошибок | **выполнено** | Deployment/Service/PDB, HPA, Ingress — `deploy/k8s/`; HPA 2→4→5 (`evidence/loadtest/final-k8s/hpa-monitor.csv`); Redis Helm 28.3.20 (`evidence/k8s/03-redis-install.log`); NGINX Ingress (`evidence/k8s/ingress-smoke-summary.json`); kubeconform 13/13 Valid (`evidence/k8s/`; проверка выполнена, см. README) |
| 3a | Рекомендация ТЗ: кластер Kind (предпочтительно) или Minikube | **частично** | Kind и Minikube не запустились под DSH-песочницей (вложенный docker → permission denied; логи `evidence/k8s/kind-create.log`, `minikube-create.log`); фактически использован полноценный Kubernetes **K3s v1.37.4+k3s1** в Docker. Kind-конфиг, Makefile и инструкция приложены; Kind-путь в этой среде не проверялся (`docs/platform-decision.md`) |
| 4 | Prometheus + Grafana (Helm), 2–3 дашборда (RPS, latency, anomaly_rate), Alertmanager-правило «аномалий >5/мин» | **выполнено** | Prometheus 31.3.1 и Grafana 10.5.15 в Helm (`evidence/k8s/helm-list.txt`); 3 дашборда (`evidence/monitoring/grafana-dashboard-*.json`), PNG (`evidence/monitoring/*.png`); правило `HighAnomalyRate` = `sum(rate(anomalies_total[1m])) * 60 > 5`, `for: 30s` (`evidence/monitoring/prometheus-rules-final.json`); Alertmanager active-алерт (`alertmanager-alerts-final.json`) |
| 5 | Нагрузочный тест ≥1000 RPS 5 минут, HPA до ≥4 реплик, latency <50 мс (или документированные значения) | **выполнено** | 556 410 запросов, 0 ошибок, 1 854,79 RPS, p95 16 мс, p99 21 мс (`final-k8s/final_stats.csv`); HPA 2→4→5, пик 5 (`final-k8s/hpa-monitor.csv`); серверный p95 0,95 мс (`final-prometheus-summary.json`). Методика и «до/после» — `docs/loadtest.md` |
| 6 | Docker-образ <300 МБ | **выполнено** | `go-service:local` 20,6 МБ по `docker images` (`evidence/docker/docker-images.txt`); multi-stage distroless (`Dockerfile`), smoke с Redis и graceful shutdown (`evidence/docker/`) |
| 7 | Отчёт 5–10 страниц (PDF/DOCX), презентация 8–15 слайдов, git-репозиторий с README | **выполнено** | `report/report.docx` (9 страниц), `report/report.pdf` (9 страниц, 514 КБ), `report/report.md`; `report/slides.pptx` (13 слайдов, заметки докладчика у всех), `report/slides.pdf`; `README.md`; git-история с тегами `stage-0`…`stage-5` (и финальным коммитом) |
| 8 | Все доказательства сохранены: скриншоты/логи/JSON/CSV/YAML/исходники | **выполнено** | `evidence/` — см. `evidence/README.md`; 3 PNG Grafana (`evidence/monitoring/screenshots.md`); сырые CSV/HTML Locust, hpa-monitor, Prometheus range JSON, логи сервиса, `kubectl`-выгрузки, Helm-values, YAML |

## Дополнительные проверки

| Проверка | Результат |
|---|---|
| `go test ./...`, `go vet ./...`, `gofmt` | PASS / без замечаний / clean (`evidence/go/`) |
| Redis-кэш и TTL | LLEN=31, TTL≈3600, `highload:analysis` JSON (`evidence/docker/redis-cache.txt`) |
| Деградация без Redis | health=degraded, cache.healthy=false, ingest работает (`evidence/go/degraded-mode/`) |
| Graceful shutdown | SIGTERM → «shutdown signal received» → «service stopped» (`evidence/docker/service.log`) |
| Ingress-маршруты | /healthz, /ingest, /analyze, /metrics, /readyz = 200 (`evidence/k8s/ingress-smoke-summary.json`) |
| Prometheus targets | go-service UP; в финале 5 реплик (`evidence/loadtest/final-prometheus-summary.json`, `final-k8s/`) |
| Алерт | firing + доставлен в Alertmanager (`evidence/monitoring/prometheus-alerts-final.json`, `alertmanager-alerts-final.json`) |
| Рестарты/OOM go-service за тест | 0 (`final-k8s/pods.txt`, `events.txt`) |
| kubeconform | 13 ресурсов / 7 файлов, Valid; Helm-шаблоны рендерятся |

## Что осталось сделать вручную

1. **ФИО автора.** В отчёте и презентации указано «Никитос» (имя из окружения). При
   необходимости заменить на полное ФИО и группу: `scripts/build_report.py`,
   `scripts/build_slides.py` → пересобрать; либо поправить в Word/PowerPoint.
2. **Публикация репозитория.** Локальный git готов; удалённый репозиторий (GitHub/GitLab)
   не создавался, т.к. нужны ваши аккаунт/токен. `git remote add origin <url> && git push -u origin master`.
3. **Kind-проверка (если преподаватель строго требует Kind/Minikube).** На машине без
   ограничений DSH выполнить раздел Kind из README/Makefile. В этой среде фактически
   проверен K3s-путь.
4. **Секреты.** Пароли `redis-auth` и `grafana-admin` — учебные dev-значения. Для реального
   использования заменить и вынести из git.
5. **Кластер.** K3s-контейнер `highload-k3s` после завершения можно остановить/удалить:
   `powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1 [-Remove]`.
6. **Скриншоты.** Сделаны через встроенный браузер DSH (1280×486). Если нужны более
   крупные/другой набор — переснимите Grafana при запущенном port-forward (URL в
   `evidence/monitoring/screenshots.md`).
7. **PDF-отчёт** собран через офисный конвертер DSH; при правке DOCX пересоберите PDF
   (Word/LibreOffice или `office_convert`).

## Итог

**8 из 8 критериев приёмки выполнены.** Единственное отклонение от рекомендаций ТЗ —
использование K3s вместо Kind/Minikube из-за ограничений DSH-песочницы; оно
задокументировано, а Kind-путь подготовлен для обычной машины. Все заявленные цифры
подтверждаются сохранёнными артефактами.
