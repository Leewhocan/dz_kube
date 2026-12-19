# Install namespaces, secrets, monitoring ConfigMaps, all Helm releases and the app.
# Prerequisite: a reachable cluster and go-service:local imported into it; see
# scripts/start-k3s.ps1 (actual lab path) or README section "Kind".
param(
    [string]$KubeConfig = '',
    [switch]$SkipApp
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$tools = Join-Path $root 'tools'
$env:PATH = "$tools;$env:PATH"
if ($KubeConfig) { $env:KUBECONFIG = $KubeConfig }
if (-not $env:KUBECONFIG) {
    $candidate = Join-Path $tools 'kubeconfig-k3s\config'
    if (Test-Path $candidate) { $env:KUBECONFIG = $candidate } else { $env:KUBECONFIG = Join-Path $HOME '.kube\config' }
}
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $tools 'kubecache' }
foreach ($d in @('kubecache', 'helm\cache', 'helm\config', 'helm\data')) { New-Item -ItemType Directory -Force -Path (Join-Path $tools $d) | Out-Null }
$env:HELM_CACHE_HOME = Join-Path $tools 'helm\cache'
$env:HELM_CONFIG_HOME = Join-Path $tools 'helm\config'
$env:HELM_DATA_HOME = Join-Path $tools 'helm\data'
$helm = Join-Path $tools 'helm.exe'; if (-not (Test-Path $helm)) { $helm = 'helm' }
$kubectl = Join-Path $tools 'kubectl.exe'; if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }

& $kubectl cluster-info | Out-Host
if ($LASTEXITCODE -ne 0) { throw 'Кластер недоступен. Сначала запустите scripts\start-k3s.ps1.' }

Write-Host '=== Namespaces, dev secrets, Grafana ConfigMaps ==='
& $kubectl apply -f deploy\k8s\namespaces.yaml -f deploy\k8s\secrets.yaml -f deploy\k8s\monitoring-configmaps.yaml | Out-Host
if ($LASTEXITCODE -ne 0) { throw 'kubectl apply базовых манифестов завершился с ошибкой' }

Write-Host '=== Helm repositories ==='
& $helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update | Out-Null
& $helm repo add grafana https://grafana.github.io/helm-charts --force-update | Out-Null
& $helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx --force-update | Out-Null
& $helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server --force-update | Out-Null
& $helm repo add bitnami https://charts.bitnami.com/bitnami --force-update | Out-Null
& $helm repo update | Out-Host

$releases = @(
    @{ Name = 'ingress-nginx'; Chart = 'ingress-nginx/ingress-nginx'; Namespace = 'ingress-nginx'; Version = '4.15.1'; Values = 'deploy\helm-values\ingress-nginx-values.yaml'; Extra = @('--create-namespace') },
    @{ Name = 'metrics-server'; Chart = 'metrics-server/metrics-server'; Namespace = 'kube-system'; Version = '3.14.0'; Values = 'deploy\helm-values\metrics-server-values.yaml'; Extra = @() },
    @{ Name = 'redis'; Chart = 'bitnami/redis'; Namespace = 'highload'; Version = '28.3.20'; Values = 'deploy\helm-values\redis-values.yaml'; Extra = @() },
    @{ Name = 'prometheus'; Chart = 'prometheus-community/prometheus'; Namespace = 'monitoring'; Version = '31.3.1'; Values = 'deploy\helm-values\prometheus-values.yaml'; Extra = @() },
    @{ Name = 'grafana'; Chart = 'grafana/grafana'; Namespace = 'monitoring'; Version = '10.5.15'; Values = 'deploy\helm-values\grafana-values.yaml'; Extra = @() }
)
foreach ($r in $releases) {
    Write-Host "=== Helm release: $($r.Name) ==="
    $helmArgs = @('upgrade', '--install', $r.Name, $r.Chart, '--namespace', $r.Namespace, '--version', $r.Version, '-f', $r.Values, '--wait', '--timeout', '9m')
    if ($r.Name -eq 'ingress-nginx') { $helmArgs += '--create-namespace' }
    & $helm @helmArgs | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Helm release $($r.Name) завершился с ошибкой" }
}

if (-not $SkipApp) {
    Write-Host '=== Deploying go-service, HPA and Ingress ==='
    & $kubectl apply -f deploy\k8s\configmap.yaml -f deploy\k8s\go-service.yaml -f deploy\k8s\hpa.yaml -f deploy\k8s\ingress.yaml | Out-Host
    & $kubectl -n highload rollout status deployment/go-service --timeout=240s | Out-Host
    & $kubectl get hpa,pods,svc,ingress -n highload -o wide | Out-Host
}

Write-Host ''
Write-Host 'Готово. Полезное:'
Write-Host '  kubectl get all -n highload'
Write-Host '  kubectl port-forward -n monitoring svc/grafana 3000:80'
Write-Host '  kubectl port-forward -n monitoring svc/prometheus-server 9090:80'
Write-Host '  http://localhost:8080/healthz (Ingress)'
Write-Host 'Перед финальным нагрузочным тестом: powershell -ExecutionPolicy Bypass -File scripts\reset-hpa.ps1'
