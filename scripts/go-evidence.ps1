# Reproducible Go evidence collection (run from the repository root):
#   powershell -ExecutionPolicy Bypass -File scripts\go-evidence.ps1
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'go-env.ps1')

$enc = New-Object System.Text.UTF8Encoding($false)
$root = (Get-Location).Path
New-Item -ItemType Directory -Force -Path (Join-Path $root 'evidence\go') | Out-Null

function Save-Text([string]$RelativePath, [string]$Text) {
    [IO.File]::WriteAllText((Join-Path $root $RelativePath), $Text, $enc)
}

& go build -trimpath -ldflags '-s -w -X main.version=1.0.0-local' -o tools\service.exe ./cmd/service
Save-Text 'evidence\go\go-build.txt' ("command: go build -trimpath -ldflags '-s -w -X main.version=1.0.0-local' -o tools\service.exe ./cmd/service`nexit_code=$LASTEXITCODE`n")

$fmt = [string](& gofmt -l cmd internal 2>&1 | Out-String)
if (-not $fmt.Trim()) { $fmt = "gofmt clean`n" }
Save-Text 'evidence\go\gofmt.txt' $fmt

$lineInfo = @()
$nonTest = 0
$test = 0
foreach ($f in Get-ChildItem cmd, internal -Recurse -Filter *.go) {
    $n = (Get-Content $f.FullName).Count
    if ($f.Name -like '*_test.go') { $test += $n; $kind = 'test' } else { $nonTest += $n; $kind = 'src' }
    $lineInfo += ("{0,4} {1,6} {2}" -f $n, $kind, $f.FullName.Substring($root.Length + 1))
}
$lineInfo += "TOTAL source lines: $nonTest"
$lineInfo += "TOTAL test lines: $test"
$lineInfo += "TOTAL Go lines: $($nonTest + $test)"
Save-Text 'evidence\go\line-count.txt' (($lineInfo -join "`n") + "`n")

$vet = [string](& go vet ./... 2>&1 | Out-String)
$vx = $LASTEXITCODE
Save-Text 'evidence\go\go-vet.txt' ("command: go vet ./...`nexit_code=$vx`n$vet")
if ($vx -ne 0) { throw "go vet failed with exit code $vx" }

$tests = [string](& go test -v -count=1 ./... 2>&1 | Out-String)
$tx = $LASTEXITCODE
Save-Text 'evidence\go\go-test.txt' ("command: go test -v -count=1 ./...`nexit_code=$tx`n$tests")
if ($tx -ne 0) { throw "go test failed with exit code $tx" }

& go run ./cmd/eval -out evidence\go\synthetic-eval.json 2> evidence\go\synthetic-eval.stderr.txt | Out-File -Encoding utf8 evidence\go\synthetic-eval.stdout.txt
if ($LASTEXITCODE -ne 0) { throw "synthetic eval failed" }
Write-Host "Go evidence written to evidence/go"
