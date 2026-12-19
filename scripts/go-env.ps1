# Dot-source this file from PowerShell to use the project-local Go toolchain and caches.
#   . .\scripts\go-env.ps1
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$GoBin = Join-Path $ProjectRoot 'tools\go\bin'
if (-not (Test-Path $GoBin)) {
    Write-Warning "Go toolchain not found at $GoBin. Install Go or run scripts/install-tools.ps1 first."
}
$env:GOPATH = Join-Path $ProjectRoot 'tools\gopath'
$env:GOCACHE = Join-Path $ProjectRoot 'tools\gocache'
$env:GOMODCACHE = Join-Path $ProjectRoot 'tools\gopath\pkg\mod'
$env:GOTMPDIR = Join-Path $ProjectRoot 'tools\gotmp'
$env:PATH = "$GoBin;$(Join-Path $ProjectRoot 'tools');$env:PATH"
$env:GOTOOLCHAIN = 'local'
New-Item -ItemType Directory -Force -Path $env:GOPATH, $env:GOCACHE, $env:GOMODCACHE, $env:GOTMPDIR | Out-Null
