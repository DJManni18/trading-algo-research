# Registers a Task Scheduler task that starts the spread logger (with its restart loop) when
# you log on to Windows. Run once from a normal PowerShell window:
#   powershell -ExecutionPolicy Bypass -File scripts\register_log_spreads_task.ps1
# Remove it again with:  Unregister-ScheduledTask -TaskName "tradealgo log-spreads" -Confirm:$false
# It runs as you, only when you're logged on (the MT5 terminal needs your desktop session), and
# initialize() starts the Fusion terminal itself if it isn't already open.
$repo = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$repo\scripts\log_spreads.cmd`"" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = "PT1M"   # give the network a minute after logon
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName "tradealgo log-spreads" -Action $action -Trigger $trigger `
    -Settings $settings -Description "Read-only MT5 spread logger (trading-algo research)" -Force
