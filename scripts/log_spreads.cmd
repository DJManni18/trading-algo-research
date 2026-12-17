@echo off
rem Supervisor for the read-only spread logger: restarts it 30 s after any exit (crash,
rem watchdog exit after a hung MT5 call, failed reconnect). Close the window to stop it.
rem Log: logs\log_spreads_fusion.log   Data: data\spreads\fusion\YYYY-MM-DD.csv
title tradealgo log-spreads (fusion)
cd /d "%~dp0.."
:loop
"%~dp0..\.venv\Scripts\tradealgo.exe" log-spreads --broker fusion
echo [%date% %time%] log-spreads exited with code %errorlevel%; restarting in 30 s >> logs\log_spreads_supervisor.log
timeout /t 30 /nobreak >nul
goto loop
