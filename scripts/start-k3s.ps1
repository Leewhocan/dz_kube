# Start the lab Kubernetes cluster as a K3s container and import go-service:local.
# Why K3s: see docs/platform-decision.md. On a normal machine Kind/Minikube are the
# preferred options; this script is the reproducible path actually used here.
#
#   powershell -ExecutionPolicy Bypass -File scripts\start-k3s.ps1
param(
    [switch]$RebuildImage,
    [string]$Version = '1.0.0'
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$tools = Join-Path $root 'tools'
$env:PATH = "$tools;$env:PATH"
New-Item -ItemType Directory -Force -Path (Join-Path $tools 'kubeconfig-k3s'), (Join-Path $tools 'kubecache') | Out-Null
if (-not $env:KUBECONFIG) { $env:KUBECONFIG = Join-Path $tools 'kubeconfig-k3s\config' }
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $tools 'kubecache' }
$kubectl = Join-Path $tools 'kubectl.exe'
if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }
$k3sImage = 'rancher/k3s:v1.37.4-k3s1'
$cluster = 'highload-k3s'
$codeImage = 'go-service:local'

& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop не запущен или недоступен. Запустите Docker Desktop и повторите.' }

$exists = @(& docker ps -a --format '{{.Names}}' | Where-Object { $_ -eq $cluster })
if ($exists.Count -eq 0) {
    Write-Host "=== Creating K3s container ($k3sImage) ==="
    & docker run -d --name $cluster --hostname $cluster --privileged --restart unless-stopped `
        --volume highload-k3s-data:/var/lib/rancher/k3s `
        -p 6443:6443 -p 8080:30080 -p 8443:30443 `
        $k3sImage server --disable traefik --disable servicelb --disable metrics-server `
        --tls-san 127.0.0.1 --write-kubeconfig-mode 644 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'docker run для K3s завершился с ошибкой' }
} else {
    $running = @(& docker ps --format '{{.Names}}' | Where-Object { $_ -eq $cluster })
    if ($running.Count -eq 0) { & docker start $cluster | Out-Null }
}

Write-Host '=== Waiting for K3s kubeconfig ==='
$kc = $null
for ($i = 0; $i -lt 80; $i++) {
    Start-Sleep -Seconds 3
    $t = & docker exec $cluster cat /etc/rancher/k3s/k3s.yaml 2>$null | Out-String
    if ($LASTEXITCODE -eq 0 -and $t -match 'server:') { $kc = $t; break }
}
if (-not $kc) { throw 'K3s kubeconfig не появился за 4 минуты; смотрите docker logs highload-k3s' }
[IO.File]::WriteAllText($env:KUBECONFIG, $kc, (New-Object System.Text.UTF8Encoding($false)))

Write-Host '=== Waiting for the node to become Ready ==='
& $kubectl wait --for=condition=Ready nodes --all --timeout=240s | Out-Host
& $kubectl get nodes -o wide | Out-Host

Write-Host '=== Building image if needed ==='
$needBuild = $RebuildImage
if (-not $needBuild) {
    & docker image inspect $codeImage *> $null
    if ($LASTEXITCODE -ne 0) { $needBuild = $true }
}
if ($needBuild) {
    & docker build --build-arg "VERSION=$Version" -t $codeImage . | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'docker build завершился с ошибкой' }
}

Write-Host '=== Importing go-service image into K3s containerd ==='
$tar = Join-Path $tools 'go-service.tar'
& docker save $codeImage -o $tar | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'docker save завершился с ошибкой' }
& docker cp $tar "${cluster}:/tmp/go-service.tar" | Out-Null
& docker exec $cluster ctr -a /run/k3s/containerd/containerd.sock -n k8s.io images import /tmp/go-service.tar | Out-Host
if ($LASTEXITCODE -ne 0) { throw 'ctr images import завершился с ошибкой' }

Write-Host ''
Write-Host 'K3s готов. Дальше:'
Write-Host "  `$env:KUBECONFIG = '$env:KUBECONFIG'"
Write-Host "  `$env:PATH = '$tools;' + `$env:PATH"
Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\install-platform.ps1'
Write-Host 'Ingress: http://localhost:8080 (NodePort 30080 проброшен на 8080).'
