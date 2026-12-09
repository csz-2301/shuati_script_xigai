@echo off
rem 用法：双击本文件即可启动刷题程序（不需要 exe，用系统里的 Python 跑）
setlocal
cd /d "%~dp0"
set "SCRIPT=%~dp0习概刷题.py"

for %%P in (
  "C:\ProgramData\anaconda3\python.exe"
  "C:\Users\TB16p\anaconda3\python.exe"
  "C:\Users\TB16p\AppData\Local\Microsoft\WindowsApps\python.exe"
  "C:\Users\TB16p\AppData\Local\Programs\Python\Python313\python.exe"
  "C:\Users\TB16p\AppData\Local\Programs\Python\Python312\python.exe"
  "python.exe"
) do (
  if exist "%%~fP" (
    "%%~fP" -c "import tkinter" >nul 2>&1
    if not errorlevel 1 (
      if exist "%%~dpPpythonw.exe" (
        start "" "%%~dpPpythonw.exe" "%SCRIPT%"
      ) else (
        start "" "%%~fP" "%SCRIPT%"
      )
      goto :done
    )
  )
)

echo.
echo  没找到带 tkinter 的 Python。
echo  请直接双击同目录下的「习概刷题.exe」。
echo.
pause
:done
endlocal
