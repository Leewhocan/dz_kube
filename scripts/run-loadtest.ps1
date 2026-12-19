# Orchestrates one Locust run plus an HPA/pod monitor.
#
# Example:
#   $env:LOCUST_PYTHON = "C:\path\to\python.exe"
#   powershell -ExecutionPolicy Bypass -File scripts\run-loadtest.ps1 `
#       -Tag calibrate -Users 150 -SpawnRate 20 -RunTime 1m -Target http://localhost:8080
#
# Locust's PYTHONPATH points to loadtest\pydeps (Windows) where Locust/pywin32
# can be installed locally with:
#   uv pip install --target loadtest\pydeps locust   (or pip install --target ...)
# On Linux use `locust` from your venv, or pass -PythonPath and install Locust normally.
param(
    [Parameter(Mandatory = $true)][string]$Tag,
    [int]$Users = 150,
    [int]$SpawnRate = 20,
    [string]$RunTime = '5m',
    [string]$Target = 'http://localhost:8080',
    [string]$PythonPath = '',
    [int]$Workers = 0
)
$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$tools = Join-Path $root 'tools'
$kubectl = Join-Path $tools 'kubectl.exe'
if (-not (Test-Path $kubectl)) { $kubectl = 'kubectl' }
$enc = New-Object System.Text.UTF8Encoding($false)

function Save-Text([string]$path, [string]$text) {
    $dir = Split-Path -Parent $path
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    [IO.File]::WriteAllText($path, $text, $enc)
}
function RuntimeSeconds([string]$rt) {
    if ($rt -match '^(\d+)\s*([smh]?)$') {
        $n = [int]$Matches[1]
        switch ($Matches[2]) { 'h' { return $n * 3600 } 'm' { return $n * 60 } default { return $n } }
    }
    throw "Unsupported RunTime '$rt' (use e.g. 60s, 5m, 1h)"
}

if (-not $env:KUBECONFIG) {
    $candidate = Join-Path $tools 'kubeconfig-k3s\config'
    if (Test-Path $candidate) { $env:KUBECONFIG = $candidate }
}
if (-not $env:KUBECACHEDIR) { $env:KUBECACHEDIR = Join-Path $tools 'kubecache' }
if (-not $env:HELM_CACHE_HOME) { $env:HELM_CACHE_HOME = Join-Path $tools 'helm\cache' }
$env:PATH = "$tools;$env:PATH"
if (-not $PythonPath) {
    if ($env:LOCUST_PYTHON) { $PythonPath = $env:LOCUST_PYTHON } else { $PythonPath = 'python' }
}
$deps = Join-Path $root 'loadtest\pydeps'
if (Test-Path $deps) {
    $env:PYTHONPATH = @($deps, (Join-Path $deps 'win32'), (Join-Path $deps 'win32\lib'), (Join-Path $deps 'pywin32_system32')) -join ';'
    $env:PATH = "$(Join-Path $deps 'pywin32_system32');$env:PATH"
}

$resultsDir = Join-Path $root 'loadtest\results'
$evidenceDir = Join-Path $root 'evidence\loadtest'
New-Item -ItemType Directory -Force -Path $resultsDir, $evidenceDir | Out-Null

$runSeconds = RuntimeSeconds $RunTime
$monitorSeconds = $runSeconds + 15
$monitorCsv = Join-Path $evidenceDir "$Tag-hpa-monitor.csv"
$monitorLog = Join-Path $evidenceDir "$Tag-monitor.log"
$monitorErr = Join-Path $evidenceDir "$Tag-monitor.err.log"
$locustLog = Join-Path $evidenceDir "$Tag-locust.log"
$locustOut = Join-Path $evidenceDir "$Tag-locust.stdout.txt"
$csvPrefix = Join-Path $resultsDir $Tag
$htmlPath = Join-Path $resultsDir "$Tag.html"
$metaPath = Join-Path $evidenceDir "$Tag-run.txt"

$startedAt = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffK')
Save-Text $metaPath @"
tag=$Tag
started_at=$startedAt
target=$Target
users=$Users
spawn_rate=$SpawnRate
run_time=$RunTime
run_seconds=$runSeconds
workers=$Workers
python=$PythonPath
locustfile=$(Join-Path $root 'loadtest\locustfile.py')
csv_prefix=$csvPrefix
html=$htmlPath
kubeconfig=$env:KUBECONFIG
"@

Write-Host "=== Starting monitor ($monitorSeconds s) and Locust ($RunTime, $Users users, workers=$Workers, target $Target) ==="
$monitor = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $PSScriptRoot 'monitor-loadtest.ps1'), '-OutCsv', $monitorCsv, '-DurationSeconds', "$monitorSeconds", '-IntervalSeconds', '5') -RedirectStandardOutput $monitorLog -RedirectStandardError $monitorErr -PassThru -WindowStyle Hidden
Write-Host "monitor_pid=$($monitor.Id)"
Start-Sleep -Seconds 3

$commonArgs = @(
    '-m', 'locust',
    '-f', (Join-Path $root 'loadtest\locustfile.py'),
    '--host', $Target,
    '-u', "$Users",
    '-r', "$SpawnRate",
    '--run-time', $RunTime,
    '--csv', $csvPrefix,
    '--csv-full-history',
    '--html', $htmlPath,
    '--only-summary'
)
$locStart = Get-Date
if ($Workers -gt 0) {
    # Distributed mode: master coordinates N worker processes; only workers send load.
    $masterPort = 5557
    $masterLog = Join-Path $evidenceDir "$Tag-master.log"
    $masterErr = Join-Path $evidenceDir "$Tag-master.err.log"
    $masterArgs = @('-m', 'locust', '-f', (Join-Path $root 'loadtest\locustfile.py'), '--headless', '--master',
        '--master-bind-host', '127.0.0.1', '--master-bind-port', "$masterPort",
        '--expect-workers', "$Workers", '--expect-workers-max-wait', '90',
        '--host', $Target, '-u', "$Users", '-r', "$SpawnRate", '--run-time', $RunTime,
        '--csv', $csvPrefix, '--csv-full-history', '--html', $htmlPath, '--only-summary', '--loglevel', 'INFO')
    $master = Start-Process -FilePath $PythonPath -ArgumentList $masterArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $masterLog -RedirectStandardError $masterErr
    Write-Host "master_pid=$($master.Id)"
    Start-Sleep -Seconds 3
    $workerProcs = @()
    for ($w = 1; $w -le $Workers; $w++) {
        $wLog = Join-Path $evidenceDir "$Tag-worker-$w.log"
        $wErr = Join-Path $evidenceDir "$Tag-worker-$w.err.log"
        $workerArgs = @('-m', 'locust', '-f', (Join-Path $root 'loadtest\locustfile.py'), '--worker',
            '--master-host', '127.0.0.1', '--master-port', "$masterPort", '--loglevel', 'INFO')
        $workerProcs += Start-Process -FilePath $PythonPath -ArgumentList $workerArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $wLog -RedirectStandardError $wErr
    }
    $locTimeoutMs = ($runSeconds + 150) * 1000
    try { [void]$master.WaitForExit($locTimeoutMs) } catch { }
    if (-not $master.HasExited) {
        Write-Host "master did not exit in time; killing"
        Stop-Process -Id $master.Id -Force -ErrorAction SilentlyContinue
        $locExit = 1
    } else { $locExit = $master.ExitCode }
    foreach ($wp in $workerProcs) {
        if (-not $wp.HasExited) { Stop-Process -Id $wp.Id -Force -ErrorAction SilentlyContinue }
    }
    $locSeconds = [math]::Round(((Get-Date) - $locStart).TotalSeconds, 1)
    $locText = (Get-Content $masterLog -Raw -ErrorAction SilentlyContinue) + "`n" + (Get-Content $masterErr -Raw -ErrorAction SilentlyContinue)
    Save-Text $locustLog $locText
    Save-Text $locustOut ("exit_code=$locExit`nelapsed_seconds=$locSeconds`nworkers=$Workers`n" + $locText)
} else {
    $locustArgs = $commonArgs + @('--headless', '--loglevel', 'INFO')
    $locText = & $PythonPath @locustArgs 2>&1 | Out-String
    $locExit = $LASTEXITCODE
    $locSeconds = [math]::Round(((Get-Date) - $locStart).TotalSeconds, 1)
    Save-Text $locustLog $locText
    Save-Text $locustOut ("exit_code=$locExit`nelapsed_seconds=$locSeconds`nworkers=0`n" + $locText)
}
Write-Host "locust_exit=$locExit locust_elapsed_s=$locSeconds"
($locText -split "`n" | Select-Object -Last 30) -join "`n"

# Keep the HPA/pod monitor alive briefly after load, then stop it. Its CSV already
# contains the scale-up timeline; post-load samples are not needed for the report.
Start-Sleep -Seconds 3
$still = Get-Process -Id $monitor.Id -ErrorAction SilentlyContinue
if ($still) {
    Stop-Process -Id $monitor.Id -Force -ErrorAction SilentlyContinue
    Write-Host "monitor stopped pid=$($monitor.Id)"
}

$finishedAt = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffK')
Add-Content -Path $metaPath -Value "finished_at=$finishedAt`nlocust_exit=$locExit`nlocust_elapsed_seconds=$locSeconds" -Encoding UTF8

# Collect post-test Kubernetes state into evidence (and keep raw JSON for audits).
& $kubectl get hpa go-service -n highload -o wide 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-hpa-get.txt") $_ }
& $kubectl describe hpa go-service -n highload 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-hpa-describe.txt") $_ }
& $kubectl get pods -n highload -o wide 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-pods.txt") $_ }
& $kubectl get pods -n highload -l app.kubernetes.io/name=go-service -o json 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-pods.json") $_ }
& $kubectl get hpa go-service -n highload -o json 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-hpa.json") $_ }
& $kubectl top pods -n highload 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-top-pods.txt") $_ }
& $kubectl get events -n highload --sort-by=.lastTimestamp 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-events.txt") $_ }
& $kubectl logs -n highload -l app.kubernetes.io/name=go-service --tail=60 --prefix 2>&1 | Out-String | ForEach-Object { Save-Text (Join-Path $evidenceDir "$Tag-service-logs.txt") $_ }

# Copy the raw Locust CSV/HTML into evidence too.
foreach ($pattern in @("${Tag}_stats.csv", "${Tag}_stats_history.csv", "${Tag}_failures.csv", "${Tag}_exceptions.csv", "$Tag.html")) {
    $src = Join-Path $resultsDir $pattern
    if (Test-Path $src) { Copy-Item $src (Join-Path $evidenceDir $pattern) -Force }
}
Write-Host "=== Done. Results: $resultsDir ; evidence: $evidenceDir ==="
if ($locExit -ne 0) { exit $locExit }
