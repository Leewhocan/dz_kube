# Выбор локального кластера: Kind → Minikube → K3s

## Что произошло

| Попытка | Команда | Результат |
|---|---|---|
| Kind | `kind create cluster --name highload --config deploy/k8s/kind-config.yaml` | `permission denied while trying to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine` (kind вызывает `docker` как дочерний процесс; прямой `docker` в том же запуске работал) |
| Minikube (профиль пользователя) | `minikube start -p highload --driver=docker ...` | `Access is denied` при записи `~/.minikube/logs/lastStart.txt` и временного лога |
| Minikube (локальный `MINIKUBE_HOME`) | `MINIKUBE_HOME=<repo>/tools/minikube-home minikube start ...` | `PROVIDER_DOCKER_VERSION_EXIT_1: "docker version ..." exit status 1: permission denied ...` |
| K3s в Docker | `docker run ... rancher/k3s:v1.37.4-k3s1 server ...` | успешно; API 6443 и NodePort 30080 проброшены на localhost; кластер v1.37.4+k3s1, node Ready |

Логи: `evidence/k8s/kind-create.log`, `evidence/k8s/kind-load-image.log`,
`evidence/k8s/minikube-create.log`. Контекст: Windows 11, Docker Desktop 29.2.1;
прямой `docker` работает, но процессы, запущенные *через* kind/minikube,
получают отказ доступа к named pipe. Это ограничение вложенной контейнеризации,
а не ошибка конфигурации Kind/Minikube: конфиг Kind валиден, values и манифесты от кластера не зависят.

## Что использовано

K3s v1.37.4+k3s1 в одном Docker-контейнере:

```powershell
docker run -d --name highload-k3s --hostname highload-k3s --privileged --restart unless-stopped `
  --volume highload-k3s-data:/var/lib/rancher/k3s `
  -p 6443:6443 -p 8080:30080 -p 8443:30443 `
  rancher/k3s:v1.37.4-k3s1 server `
    --disable traefik --disable servicelb --disable metrics-server `
    --tls-san 127.0.0.1 --write-kubeconfig-mode 644
```

* `--disable traefik` — чтобы установить NGINX Ingress по заданию.
* `--disable servicelb` — NodePort/проброс портов достаточен.
* `--disable metrics-server` — устанавливаем chart metrics-server с `--kubelet-insecure-tls`.
* API: `https://127.0.0.1:6443`; kubeconfig — `tools/kubeconfig-k3s/config`.
* Ingress: `localhost:8080` → контейнер:30080 → NodePort ingress-nginx.
* Образ `go-service:local` импортирован в containerd K3s:
  `docker save` → `docker cp` → `ctr -a /run/k3s/containerd/containerd.sock -n k8s.io images import`.
* K3s — сертифицированный Kubernetes; Deployment/HPA/Ingress/Prometheus/Grafana работают
  штатно, отличий в манифестах нет. В кластере один node (control-plane), HPA
  масштабирует pod'ы на нём.

## Как повторить на обычной машине

### Kind (рекомендуется в обычной среде)

```bash
kind create cluster --name highload --config deploy/k8s/kind-config.yaml
docker build --build-arg VERSION=1.0.0 -t go-service:local .
kind load docker-image go-service:local --name highload
kubectl config use-context kind-highload
make platform
make deploy
```

`deploy/k8s/kind-config.yaml` пробрасывает host 8080 → node 30080 (NodePort
ingress-nginx). `make platform` применяет namespaces/secrets/ConfigMap и ставит
ingress-nginx 4.15.1, metrics-server 3.14.0, redis 28.3.20, prometheus 31.3.1,
grafana 10.5.15. `make deploy` применяет приложение, HPA и Ingress.

Kind-путь в ходе этой работы **не проверялся** из-за описанного отказа; он подготовлен
по тем же values/манифестам, что прошли проверку на K3s.

### Minikube

```bash
minikube start -p highload --driver=docker --cpus=4 --memory=7g --kubernetes-version=v1.37.0
minikube image load go-service:local -p highload
# те же kubectl apply / helm upgrade с deploy/helm-values и deploy/k8s
kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8080:80   # для локального curl
```

In-cluster Locust (loadtest/k8s) работает и с Minikube, т.к. ходит на ClusterIP
`ingress-nginx-controller.ingress-nginx.svc.cluster.local`. Для хостового Locust нужно
пробросить порт (и учесть, что это добавит latency, как в наших локальных прогонах).

## Воспроизведение K3s-пути (фактически выполненного)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-k3s.ps1
powershell -ExecutionPolicy Bypass -File scripts\install-platform.ps1
# тест
powershell -ExecutionPolicy Bypass -File scripts\reset-hpa.ps1
powershell -ExecutionPolicy Bypass -File scripts\run-loadtest-k8s.ps1 `
  -Tag final -MasterManifest loadtest\k8s\locust-master-final.yaml -RunSeconds 300 -ResultPrefix final -Cleanup
# остановка/удаление
powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1
powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1 -Remove
```

В используемой среде для Docker-команд требовался режим с расширенными правами; на обычной
машине достаточно запущенного Docker Desktop.

## Что это значит для оценки

Критерий «Kubernetes» выполнен: развёрнут настоящий кластер Kubernetes v1.37.4+k3s1,
в нём работают Deployment (2 реплики), HPA, Ingress NGINX, Redis (Helm), Prometheus,
Alertmanager, Grafana и metrics-server. Отклонение только в способе поднять кластер
(не Kind/Minikube, а K3s в Docker) и задокументировано; Kind-конфиг и Makefile
приложены. Если преподаватель требует именно Kind, на машине без ограничений вложенной
контейнеризации достаточно выполнить раздел «Kind» выше — приложение, YAML и Helm-values не меняются.
