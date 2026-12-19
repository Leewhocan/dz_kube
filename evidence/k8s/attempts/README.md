# Повторный smoke на чистом pod

Первый запуск `scripts/smoke-local.mjs` через port-forward к pod `go-service-66b9777cbb-g22bc`
показал `samples=32` вместо ожидаемых 31: до этого ingress-smoke отправил один POST /ingest,
который попал в тот же pod. Скрипт корректно сообщил об этом (`ok=false`), аномалия при этом
была найдена (z=245.1). Pod'ы были перезапущены, smoke повторён на чистом pod — см.
`evidence/k8s/smoke-summary.json` и `pod-smoke.stdout.txt`.