# In-cluster distributed Locust run (2 workers + 1 master) against the NGINX
# Ingress Service. This avoids Docker Desktop host-port-forward bottlenecks and
# matches the "distributed Locust" methodology.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-loadtest-k8s.ps1 `
#       -Tag calibrate -MasterManifest loadtest\k8s\locust-master-calibrate.yaml `
#       -RunSeconds 60 -ResultPrefix calibrate
#
# For the final 5-minute run use -Tag final, the final manifest, -RunSeconds 300,
# -ResultPrefix final and -Cleanup. Reset the HPA to 2 replicas before a final run.
param(
    [Parameter(Mandatory = $true)][string]$Tag,
    [Parameter(Mandatory = $true)][string]$MasterManifest,
    [int]$RunSeconds = 60,
    [string]$ResultPrefix = 'calibrate',
    [switch]$Cleanup
)
$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$tools = Join-Path $root 'tools'
$kubectl = Join-Path $tools 'kubectl.exe'
if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }
if (-not $env:KUBECONFIG) {
    $candidate = Join-Path $tools 'kubeconfig-k3s\config'
    if (Test-Path $candidate) { $env:KUBECONFIG = $candidate }
}
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $tools 'kubecache' }
$env:PATH = "$tools;$env:PATH"
$enc = New-Object System.Text.UTF8Encoding($false)
function Save-Text([string]$path, [string]$text) {
    $dir = Split-Path -Parent $path
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    [IO.File]::WriteAllText($path, $text, $enc)
}
function K([string[]]$kargs) { & $kubectl @kargs 2>&1 | Out-String }

$evidenceDir = Join-Path $root 'evidence\loadtest'
$artifactDir = Join-Path $evidenceDir "$Tag-k8s"
New-Item -ItemType Directory -Force -Path $evidenceDir, $artifactDir | Out-Null
$monitorCsv = Join-Path $artifactDir 'hpa-monitor.csv'
$monitorLog = Join-Path $artifactDir 'monitor.log'
$monitorErr = Join-Path $artifactDir 'monitor.err.log'
$startedAt = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffK')

Write-Host "=== Preparing loadtest namespace / workers / ConfigMap ==="
[void](K @('delete', 'pod', 'locust-master', '-n', 'loadtest', '--ignore-not-found', '--wait=true', '--timeout=60s'))
[void](K @('delete', 'deployment', 'locust-worker', '-n', 'loadtest', '--ignore-not-found', '--wait=true', '--timeout=60s'))
foreach ($manifest in @('loadtest\k8s\namespace.yaml', 'loadtest\k8s\locust-configmap.yaml', 'loadtest\k8s\locust-worker.yaml', 'loadtest\k8s\locust-service.yaml')) {
    $out = K @('apply', '-f', (Join-Path $root $manifest))
    Write-Host ($out.Trim())
}
$rollout = K @('-n', 'loadtest', 'rollout', 'status', 'deployment/locust-worker', '--timeout=300s')
Write-Host $rollout
Save-Text (Join-Path $artifactDir 'prepare.log') ($rollout + "`n" + (K @('get', 'pods,svc,deploy', '-n', 'loadtest', '-o', 'wide')))

Write-Host "=== Starting local HPA/pod monitor ==="
$monitor = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $PSScriptRoot 'monitor-loadtest.ps1'), '-OutCsv', $monitorCsv, '-DurationSeconds', "$($RunSeconds + 25)", '-IntervalSeconds', '5') -RedirectStandardOutput $monitorLog -RedirectStandardError $monitorErr -PassThru -WindowStyle Hidden
Write-Host "monitor_pid=$($monitor.Id)"
Start-Sleep -Seconds 8

Write-Host "=== Creating Locust master pod ($MasterManifest) ==="
$applyMaster = K @('apply', '-f', (Join-Path $root $MasterManifest))
Write-Host ($applyMaster.Trim())
Save-Text (Join-Path $artifactDir 'master-apply.log') $applyMaster

$masterDone = $false
$masterReason = ''
$waitLimit = (Get-Date).AddSeconds($RunSeconds + 150)
while ((Get-Date) -lt $waitLimit) {
    Start-Sleep -Seconds 5
    $podJson = K @('get', 'pod', 'locust-master', '-n', 'loadtest', '-o', 'json')
    try { $pod = $podJson | ConvertFrom-Json } catch { continue }
    $status = @($pod.status.containerStatuses) | Where-Object { $_.name -eq 'master' }
    if ($status -and $status.state -and $status.state.terminated) {
        $masterReason = $status.state.terminated.reason
        $masterDone = $true
        break
    }
}
if (-not $masterDone) {
    Write-Host "master did not terminate in time; collecting logs and aborting"
    Save-Text (Join-Path $artifactDir 'master-timeout-pod.json') (K @('get', 'pod', 'locust-master', '-n', 'loadtest', '-o', 'json'))
    Save-Text (Join-Path $artifactDir 'master-timeout.log') (K @('logs', '-n', 'loadtest', '-c', 'master', 'locust-master', '--tail=100'))
} else {
    Write-Host "master terminated: reason=$masterReason"
}
Start-Sleep -Seconds 2

$masterLog = K @('logs', '-n', 'loadtest', '-c', 'master', 'locust-master')
Save-Text (Join-Path $artifactDir 'locust-master.log') $masterLog
$workerLogs = K @('logs', '-n', 'loadtest', '-l', 'app=locust,role=worker', '--prefix', '--tail=80')
Save-Text (Join-Path $artifactDir 'locust-workers.log') $workerLogs
Save-Text (Join-Path $artifactDir 'master-pod.json') (K @('get', 'pod', 'locust-master', '-n', 'loadtest', '-o', 'json'))

# Wait briefly for CSV flush inside the master container, then fetch artifacts via the results sidecar.
# kubectl cp on Windows requires relative local paths (an absolute C:\... path is
# mis-parsed as a remote spec because of the drive-letter colon).
Start-Sleep -Seconds 2
Push-Location $root
foreach ($name in @("${ResultPrefix}_stats.csv", "${ResultPrefix}_stats_history.csv", "${ResultPrefix}_failures.csv", "${ResultPrefix}_exceptions.csv", "${ResultPrefix}.html")) {
    $dest = Join-Path $artifactDir $name
    $relDest = "evidence/loadtest/$Tag-k8s/$name"
    $cp = K @('cp', '-n', 'loadtest', '-c', 'results', "locust-master:/tmp/results/$name", $relDest)
    if (-not (Test-Path $dest)) { Write-Host "copy failed for $name : $cp" }
}
Pop-Location
Write-Host "=== Locust master summary ==="
($masterLog -split "`n" | Select-Object -Last 35) -join "`n"

$finishedAt = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffK')
Save-Text (Join-Path $artifactDir 'run.txt') "tag=$Tag`nmanifest=$MasterManifest`nrun_seconds=$RunSeconds`nresult_prefix=$ResultPrefix`nstarted_at=$startedAt`nfinished_at=$finishedAt`nmaster_reason=$masterReason`nmaster_manifest_args=$((Get-Content (Join-Path $root $MasterManifest) -Raw) -replace "`r",'')`n"

# Post-load state.
@('hpa-get.txt') | ForEach-Object { Save-Text (Join-Path $artifactDir $_) (K @('get', 'hpa', 'go-service', '-n', 'highload', '-o', 'wide')) }
Save-Text (Join-Path $artifactDir 'hpa-describe.txt') (K @('describe', 'hpa', 'go-service', '-n', 'highload'))
Save-Text (Join-Path $artifactDir 'pods.txt') (K @('get', 'pods', '-n', 'highload', '-o', 'wide'))
Save-Text (Join-Path $artifactDir 'pods.json') (K @('get', 'pods', '-n', 'highload', '-l', 'app.kubernetes.io/name=go-service', '-o', 'json'))
Save-Text (Join-Path $artifactDir 'hpa.json') (K @('get', 'hpa', 'go-service', '-n', 'highload', '-o', 'json'))
Save-Text (Join-Path $artifactDir 'top-pods.txt') (K @('top', 'pods', '-n', 'highload'))
Save-Text (Join-Path $artifactDir 'events.txt') (K @('get', 'events', '-n', 'highload', '--sort-by=.lastTimestamp'))
Save-Text (Join-Path $artifactDir 'service-logs.txt') (K @('logs', '-n', 'highload', '-l', 'app.kubernetes.io/name=go-service', '--tail=80', '--prefix'))
Save-Text (Join-Path $artifactDir 'loadtest-resources.txt') (K @('get', 'pods,svc,deploy', '-n', 'loadtest', '-o', 'wide'))

Start-Sleep -Seconds 2
$still = Get-Process -Id $monitor.Id -ErrorAction SilentlyContinue
if ($still) { Stop-Process -Id $monitor.Id -Force -ErrorAction SilentlyContinue; Write-Host "monitor stopped" }

if ($Cleanup) {
    Write-Host "=== Cleaning loadtest workloads ==="
    [void](K @('delete', 'pod', 'locust-master', '-n', 'loadtest', '--ignore-not-found', '--wait=true', '--timeout=60s'))
    [void](K @('delete', 'deployment', 'locust-worker', '-n', 'loadtest', '--ignore-not-found', '--wait=true', '--timeout=60s'))
    [void](K @('delete', 'service', 'locust-master', '-n', 'loadtest', '--ignore-not-found'))
    [void](K @('delete', 'configmap', 'locustfile', '-n', 'loadtest', '--ignore-not-found'))
    # Do not delete the namespace here; it is harmless and keeps a place for reruns.
    Save-Text (Join-Path $artifactDir 'resources-after-cleanup.txt') (K @('get', 'all', '-n', 'loadtest'))
}
Write-Host "=== Done: $artifactDir ==="
if (-not $masterDone) { exit 1 }
