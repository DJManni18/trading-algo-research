# Study 2 Addendum M1: start the read-only spread logger supervisor at logon.
# The supervisor (tradealgo log-spreads-supervisor) keeps the Fusion MT5 terminal and exactly one
# Study 2 spread logger running, restarting either if it stops. A repetition every 5 minutes
# relaunches the supervisor itself if it ever dies (a second copy exits at once: it holds a lock).
#
# Runs as you, only while you are logged on (LogonType Interactive): no password is stored and
# automatic Windows sign-in is not needed or changed. After a reboot it starts when you log on.
#
# Register (normal PowerShell, from the repo):
#   powershell -ExecutionPolicy Bypass -File scripts\register_s2_logger_task.ps1
# Remove:
#   Unregister-ScheduledTask -TaskName "tradealgo s2 spread logger" -Confirm:$false
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\pythonw.exe"
$arg = '-c "import sys; from tradealgo.cli import main; ' +
       'sys.exit(main([''log-spreads-supervisor'', ''--broker'', ''fusion'', ''--study'', ''s2'']))"'
$action = New-ScheduledTaskAction -Execute $py -Argument $arg -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = "PT1M"                     # give the network a minute after logon
$rep = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$trigger.Repetition = $rep.Repetition       # every 5 min, indefinitely
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "tradealgo s2 spread logger" -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force `
    -Description "Study 2 read-only MT5 spread logger supervisor (trading-algo research, M1)"
