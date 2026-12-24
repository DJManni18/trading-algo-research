@echo off
rem SUPERSEDED 2026-12-24 by the logon task (scripts/register_s2_logger_task.ps1, Addendum M1); running
rem this by hand is harmless: a second logger exits on the single-instance lock.
rem Supervisor for the read-only Study 2 spread logger (10 symbols, config/studies/s2/study.yaml).
rem Restarts it 30 s after any exit. Close the window to stop it.
rem Log: logs\log_spreads_fusion_s2.log   Data: data\spreads\fusion\s2\YYYY-MM-DD.csv (UTC dates)
title tradealgo log-spreads (fusion, Study 2)
cd /d "%~dp0.."
:loop
"%~dp0..\.venv\Scripts\tradealgo.exe" log-spreads --broker fusion --study s2
echo [%date% %time%] log-spreads s2 exited with code %errorlevel%; restarting in 30 s >> logs\log_spreads_s2_supervisor.log
timeout /t 30 /nobreak >nul
goto loop
