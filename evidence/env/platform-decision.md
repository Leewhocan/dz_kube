# Решение по кластеру (копия docs/platform-decision.md)

В используемой среде Kind и Minikube не смогли запустить вложенный `docker`: kind/minikube
вызывают docker как дочерний процесс и получают `permission denied` к named pipe
`dockerDesktopLinuxEngine`; Minikube также не смог писать в `~/.minikube/logs/lastStart.txt`.
Прямой `docker` в том же запуске работал. Логи: `evidence/k8s/kind-create.log`,
`evidence/k8s/minikube-create.log`.

Фактически использован **K3s v1.37.4+k3s1 в Docker-контейнере** `highload-k3s`
(`rancher/k3s:v1.37.4-k3s1`): API 6443, NodePort ingress-nginx 30080→host 8080,
NodePort 30443→8443, `--disable traefik --disable servicelb --disable metrics-server`,
`--tls-san 127.0.0.1`, `--write-kubeconfig-mode 644`, volume `highload-k3s-data`.
K3s — сертифицированный Kubernetes; манифесты, Helm-values, HPA, Ingress, Prometheus и
Grafana не менялись по сравнению с Kind-путём.

Kind-путь для обычной машины (Kind-конфиг + Makefile + README): `kind create cluster
--name highload --config deploy/k8s/kind-config.yaml`, `make platform`, `make deploy`.
Он подготовлен, но в этой среде не проверялся. Полная версия — `docs/platform-decision.md`.
