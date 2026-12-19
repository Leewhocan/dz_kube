# Return the HPA-managed Deployment to its minimum of 2 replicas and re-create the
# HPA so the next load test starts with a clean scale-up timeline.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$tools = Join-Path $root 'tools'
$env:PATH = "$tools;$env:PATH"
if (-not $env:KUBECONFIG) {
    $candidate = Join-Path $tools 'kubeconfig-k3s\config'
    if (Test-Path $candidate) { $env:KUBECONFIG = $candidate }
}
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $tools 'kubecache' }
$kubectl = Join-Path $tools 'kubectl.exe'; if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }

Write-Host 'Deleting HPA and scaling Deployment to 2...'
& $kubectl delete hpa go-service -n highload --ignore-not-found | Out-Host
& $kubectl scale deployment go-service -n highload --replicas=2 | Out-Host
& $kubectl -n highload rollout status deployment/go-service --timeout=180s | Out-Host
& $kubectl apply -f deploy\k8s\hpa.yaml | Out-Host

Write-Host 'Waiting for HPA CPU metrics...'
$ok = $false
for ($i = 0; $i -lt 18; $i++) {
    Start-Sleep -Seconds 5
    $out = & $kubectl get hpa go-service -n highload 2>&1 | Out-String
    if ($out -match 'cpu: \d+%') { $ok = $true; break }
}
$hpa = & $kubectl get hpa go-service -n highload -o wide | Out-String
$pods = & $kubectl get pods -n highload -l app.kubernetes.io/name=go-service -o wide | Out-String
Write-Host $hpa
Write-Host $pods
if (-not $ok) { throw 'HPA не получил метрики CPU; проверьте metrics-server' }
