# Polls HPA / pods / kubectl top during a load test and appends CSV rows.
# Normally started by scripts/run-loadtest.ps1; requires KUBECONFIG in the env.
param(
    [Parameter(Mandatory = $true)][string]$OutCsv,
    [int]$DurationSeconds = 320,
    [int]$IntervalSeconds = 5
)
$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$env:PATH = "$(Join-Path $root 'tools');$env:PATH"
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $root 'tools\kubecache' }
if (-not $env:KUBECONFIG) {
    $candidate = Join-Path $root 'tools\kubeconfig-k3s\config'
    if (Test-Path $candidate) { $env:KUBECONFIG = $candidate }
}
$kubectl = Join-Path $root 'tools\kubectl.exe'
if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }
$enc = New-Object System.Text.UTF8Encoding($false)
if (Test-Path $OutCsv) { Remove-Item $OutCsv -Force }
[IO.File]::WriteAllText($OutCsv, "timestamp,hpa_current_replicas,hpa_desired_replicas,hpa_min,hpa_max,cpu_current_pct,cpu_target_pct,scaling_active,ready_go_pods,total_go_pods,total_restarts,ingress_cpu_m,top_go_cpu_m_total,top_go_pods`n", $enc)

$started = Get-Date
$deadline = $started.AddSeconds($DurationSeconds)
while ((Get-Date) -lt $deadline) {
    $ts = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffK')
    $cur = ''; $des = ''; $min = ''; $max = ''; $cpuPct = ''; $cpuTarget = ''; $scaling = ''
    try {
        $hpa = (& $kubectl get hpa go-service -n highload -o json 2>$null | Out-String) | ConvertFrom-Json
        if ($hpa) {
            $cur = $hpa.status.currentReplicas
            $des = $hpa.status.desiredReplicas
            $min = $hpa.spec.minReplicas
            $max = $hpa.spec.maxReplicas
            if ($hpa.status.currentMetrics -and $hpa.status.currentMetrics.Count -gt 0) {
                $cm = $hpa.status.currentMetrics[0]
                if ($cm.resource -and $cm.resource.current) { $cpuPct = $cm.resource.current.averageUtilization }
                if ($cm.resource -and $cm.resource.target) { $cpuTarget = $cm.resource.target.averageUtilization }
            }
            $cond = @($hpa.status.conditions | Where-Object { $_.type -eq 'ScalingActive' } | Select-Object -First 1)
            if ($cond.Count -gt 0) { $scaling = $cond[0].status.ToString() + ':' + $cond[0].reason }
        }
    } catch { $scaling = 'hpa-error' }

    $readyGo = ''; $totalGo = ''; $restarts = ''
    try {
        $podsJson = (& $kubectl get pods -n highload -l app.kubernetes.io/name=go-service -o json 2>$null | Out-String) | ConvertFrom-Json
        $items = @($podsJson.items)
        $totalGo = $items.Count
        $readyGo = 0; $restarts = 0
        foreach ($p in $items) {
            $ready = $false
            foreach ($c in @($p.status.conditions)) {
                if ($c.type -eq 'Ready' -and $c.status -eq 'True') { $ready = $true }
            }
            if ($ready) { $readyGo++ }
            foreach ($cs in @($p.status.containerStatuses)) { $restarts += [int]$cs.restartCount }
        }
    } catch { }

    $topTotal = ''; $topPods = ''
    try {
        $top = & $kubectl top pods -n highload --no-headers 2>$null
        $sum = 0; $names = @()
        foreach ($line in @($top)) {
            if (-not $line) { continue }
            $parts = ($line -replace '\s+', ' ').Trim() -split ' '
            if ($parts.Count -lt 2) { continue }
            if ($parts[0] -notlike 'go-service-*') { continue }
            $cpuVal = $parts[1]
            if ($cpuVal -match '^(\d+)m$') { $sum += [int]$Matches[1] }
            elseif ($cpuVal -match '^(\d+)$') { $sum += [int]$Matches[1] * 1000 }
            elseif ($cpuVal -match '^(\d+(\.\d+)?)m$') { $sum += [int][double]$Matches[1] }
            $names += "$($parts[0])=$cpuVal"
        }
        $topTotal = $sum
        $topPods = ($names -join ' ')
    } catch { }

    $ingressCpu = ''
    try {
        $ingTop = & $kubectl top pods -n ingress-nginx --no-headers 2>$null
        $ingSum = 0
        foreach ($line in @($ingTop)) {
            if (-not $line) { continue }
            $parts = ($line -replace '\s+', ' ').Trim() -split ' '
            if ($parts.Count -lt 2) { continue }
            if ($parts[0] -notlike 'ingress-nginx-controller-*') { continue }
            if ($parts[1] -match '^(\d+)m$') { $ingSum += [int]$Matches[1] }
            elseif ($parts[1] -match '^(\d+)$') { $ingSum += [int]$Matches[1] * 1000 }
        }
        $ingressCpu = $ingSum
    } catch { }

    $row = @($ts, $cur, $des, $min, $max, $cpuPct, $cpuTarget, $scaling, $readyGo, $totalGo, $restarts, $ingressCpu, $topTotal, $topPods) -join ','
    [IO.File]::AppendAllText($OutCsv, $row + "`n", $enc)
    $sleepMs = $IntervalSeconds * 1000
    $elapsed = ((Get-Date) - $started).TotalMilliseconds
    $nextAt = [math]::Ceiling(($elapsed / ($IntervalSeconds * 1000))) * ($IntervalSeconds * 1000) + 50
    $wait = [int]($nextAt - $elapsed)
    if ($wait -gt 0) { Start-Sleep -Milliseconds $wait }
}
