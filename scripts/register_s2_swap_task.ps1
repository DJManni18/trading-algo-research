# Study 2 Addendum P1: read-only daily MT5 swap log, started automatically.
# Runs "tradealgo log-swaps" at logon and every 15 minutes. The command writes once per weekday
# (first success at or after 12:00 UTC) and otherwise exits at once. It is separate from the
# spread logger task and never starts, stops or logs in to MT5.
# Runs as you, only while you are logged on: no password is stored.
#
# Register: powershell -ExecutionPolicy Bypass -File scripts\register_s2_swap_task.ps1
# Remove:   Unregister-ScheduledTask -TaskName "tradealgo s2 swap logger" -Confirm:$false
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\pythonw.exe"
$arg = '-c "import sys; from tradealgo.cli import main; ' +
       'sys.exit(main([''log-swaps'', ''--broker'', ''fusion'', ''--study'', ''s2'']))"'
$action = New-ScheduledTaskAction -Execute $py -Argument $arg -WorkingDirectory $repo
$logon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$logon.Delay = "PT3M"                       # after the supervisor has started MT5
$every = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName "tradealgo s2 swap logger" -Action $action -Trigger $logon, $every `
    -Principal $principal -Settings $settings -Force `
    -Description "Study 2 read-only daily MT5 swap log (trading-algo research, Addendum P1)"
