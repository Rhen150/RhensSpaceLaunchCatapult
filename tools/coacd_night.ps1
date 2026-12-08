# Starts tools/coacd_night.sh from the Windows scheduled task "LaunchCatapult CoACD night", and keeps the PC
# awake until it ends. This PC sleeps after an hour idle (powercfg, 2026-12-05) and the run takes about
# seven; a scheduled task wakes the PC but does not keep it awake by itself.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\coacd_night.ps1 [-Dry]
#
# -Dry passes --dry on: one small piece, nothing written. What the run does is in coacd_night.sh.
param([switch]$Dry)

Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
# ES_CONTINUOUS | ES_SYSTEM_REQUIRED: no idle sleep while this process lives. The display may still go off.
[void][Win32.Power]::SetThreadExecutionState([uint32]2147483649)

$script = (Join-Path $PSScriptRoot 'coacd_night.sh') -replace '\\', '/'
$extra = ''
if ($Dry) { $extra = ' --dry' }
& 'C:\Program Files\Git\bin\bash.exe' -lc "'$script'$extra"
exit $LASTEXITCODE
