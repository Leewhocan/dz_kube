# Dot-source this file to run Locust from the project-local pydeps directory.
#   . .\scripts\locust-env.ps1
# The bundled Python interpreter is used; Locust was installed with uv into loadtest\pydeps.
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Deps = Join-Path $ProjectRoot 'loadtest\pydeps'
$env:PYTHONPATH = @(
    $Deps,
    (Join-Path $Deps 'win32'),
    (Join-Path $Deps 'win32\lib'),
    (Join-Path $Deps 'pywin32_system32')
) -join ';'
$env:PATH = "$(Join-Path $Deps 'pywin32_system32');$env:PATH"
# Set LOCUST_PYTHON before dot-sourcing to use a specific interpreter; default is "python".
if (-not $env:LOCUST_PYTHON) { $env:LOCUST_PYTHON = 'python' }
# Helper used by scripts in this repo:
function Run-Locust {
    param([Parameter(ValueFromRemainingArguments = $true)]$Arguments)
    & $env:LOCUST_PYTHON -m locust @Arguments
}
