param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.buildenv\Scripts\python.exe'
$script = Join-Path $root 'public_server.py'
$log = Join-Path $root 'server_data\watchdog.log'
function Healthy {
    try {
        $r = Invoke-RestMethod 'http://127.0.0.1:8767/api/arena' -TimeoutSec 3
        return ($null -ne $r.live -and $null -ne $r.past -and $null -ne $r.ranking)
    } catch { return $false }
}
function Log($message) {
    Add-Content -LiteralPath $log -Value "$(Get-Date -Format o) $message" -Encoding UTF8
}
if (Healthy) { if ($CheckOnly) { Write-Output 'MechaLab healthy' }; exit 0 }
if ($CheckOnly) { Write-Output 'MechaLab unhealthy'; exit 1 }
for ($i=0; $i -lt 2; $i++) { Start-Sleep -Seconds 3; if (Healthy) { exit 0 } }
$listeners = @(Get-NetTCPConnection -LocalPort 8767 -State Listen -ErrorAction SilentlyContinue)
foreach ($listener in $listeners) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if (!$proc.CommandLine -or $proc.CommandLine -notlike "*$python*" -or $proc.CommandLine -notmatch '(?i)public_server\.py') {
        Log "Port 8767 occupied by another application; left it untouched"
        exit 2
    }
    Log "Unhealthy MechaLab PID $($proc.ProcessId); restarting"
    Stop-Process -Id $proc.ProcessId -ErrorAction Stop
}
$existing = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -like "*$python*" -and $_.CommandLine -match '(?i)public_server\.py' })
if ($existing.Count -gt 0) {
    Start-Sleep -Seconds 3
    if (Healthy) { exit 0 }
    Log 'MechaLab process still initializing; retry at next check'
    exit 1
}
Start-Process -FilePath $python -ArgumentList @('-u', $script) -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root 'public_server_stdout.log') -RedirectStandardError (Join-Path $root 'public_server_stderr.log') | Out-Null
for ($i=0; $i -lt 10; $i++) { Start-Sleep -Seconds 1; if (Healthy) { Log 'Started MechaLab relay; HTTP healthy'; exit 0 } }
Log 'Relay startup failed; retry at next check'
exit 1
