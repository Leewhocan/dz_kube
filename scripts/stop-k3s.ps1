# Stop (default) or remove the K3s lab cluster container.
#   powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\stop-k3s.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$cluster = 'highload-k3s'
& docker stop $cluster | Out-Host
if ($Remove) {
    & docker rm -f $cluster | Out-Host
    & docker volume rm highload-k3s-data | Out-Host
    Write-Host 'K3s container and data volume removed.'
} else {
    Write-Host 'K3s stopped (data volume preserved). Resume with: powershell -ExecutionPolicy Bypass -File scripts\start-k3s.ps1'
}
