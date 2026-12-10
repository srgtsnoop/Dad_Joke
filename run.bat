@echo off
rem Launch with whatever Python is installed (app uses only the standard library).
where pyw >nul 2>nul && (start "" pyw "%~dp0dad-joke-generator.pyw" & exit /b)
start "" pythonw "%~dp0dad-joke-generator.pyw"