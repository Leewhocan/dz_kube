# GNU make targets for a normal Linux/macOS machine (Kind + Helm).
# The lab on Windows was actually run with scripts\start-k3s.ps1 and
# scripts\install-platform.ps1 because nested docker was blocked in the environment;
# see docs/platform-decision.md. This Makefile mirrors the same values/manifests.
#
# Quick start (Kind):
#   make all
#
# Prerequisites: go >= 1.25, docker, kubectl, helm >= 3.18, kind.
SHELL := /bin/bash
CLUSTER ?= highload
IMAGE ?= go-service:local
VERSION ?= 1.0.0
NS ?= highload

.PHONY: help test vet fmt eval build image kind-up kind-load kind-delete platform deploy dashboards go-evidence clean

help:
	@echo "Targets: test vet fmt eval build image kind-up kind-load platform deploy dashboards kind-delete all"
	@echo "Kind path: make all  (Kind -> image -> platform -> deploy)"

fmt:
	gofmt -w cmd internal

vet:
	go vet ./...

test:
	go test -v -count=1 ./...

eval:
	go run ./cmd/eval -out evidence/go/synthetic-eval.json

build:
	CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -X main.version=$(VERSION)" -o bin/go-service ./cmd/service

image:
	docker build --build-arg VERSION=$(VERSION) -t $(IMAGE) .

kind-up:
	kind create cluster --name $(CLUSTER) --config deploy/k8s/kind-config.yaml
	kubectl config use-context kind-$(CLUSTER)

kind-load:
	kind load docker-image $(IMAGE) --name $(CLUSTER)

dashboards:
	python3 scripts/generate_dashboards.py

platform:
	kubectl apply -f deploy/k8s/namespaces.yaml -f deploy/k8s/secrets.yaml -f deploy/k8s/monitoring-configmaps.yaml
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
	helm repo add grafana https://grafana.github.io/helm-charts --force-update
	helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx --force-update
	helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server --force-update
	helm repo add bitnami https://charts.bitnami.com/bitnami --force-update
	helm repo update
	helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx --namespace ingress-nginx --create-namespace --version 4.15.1 -f deploy/helm-values/ingress-nginx-values.yaml --wait --timeout 9m
	helm upgrade --install metrics-server metrics-server/metrics-server --namespace kube-system --version 3.14.0 -f deploy/helm-values/metrics-server-values.yaml --wait --timeout 9m
	helm upgrade --install redis bitnami/redis --namespace $(NS) --version 28.3.20 -f deploy/helm-values/redis-values.yaml --wait --timeout 9m
	helm upgrade --install prometheus prometheus-community/prometheus --namespace monitoring --version 31.3.1 -f deploy/helm-values/prometheus-values.yaml --wait --timeout 9m
	helm upgrade --install grafana grafana/grafana --namespace monitoring --version 10.5.15 -f deploy/helm-values/grafana-values.yaml --wait --timeout 9m

deploy:
	kubectl apply -f deploy/k8s/configmap.yaml -f deploy/k8s/go-service.yaml -f deploy/k8s/hpa.yaml -f deploy/k8s/ingress.yaml
	kubectl -n $(NS) rollout status deployment/go-service --timeout=240s
	kubectl get hpa,pods,svc,ingress -n $(NS) -o wide

all: kind-up image kind-load platform deploy
	@echo "Ingress: http://localhost:8080/healthz"

kind-delete:
	kind delete cluster --name $(CLUSTER)

clean:
	rm -rf bin
