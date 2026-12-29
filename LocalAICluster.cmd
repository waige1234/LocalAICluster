@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Create the project environment first. See README.md or docs\PREVIEW.md.
  popd
  exit /b 2
)
if not exist "apps\dashboard\node_modules\vue\dist\vue.global.prod.js" (
  echo Install dashboard dependencies as described in README.md.
  popd
  exit /b 3
)
echo Open http://127.0.0.1:8765/ and use the temporary credential in .private\dashboard.key.
echo Press Ctrl+C to stop. No models are loaded automatically.
"%PY%" -B -X utf8 -m api.web --mesh
set "result=%errorlevel%"
popd
exit /b %result%
