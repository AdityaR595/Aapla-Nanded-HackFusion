param([string]$PythonBin = $env:AAPLA_PYTHON_BIN)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if ((Test-Path "backend/.env") -or (Test-Path "frontend/.env")) { throw "Use a fresh extraction without deployment .env files." }
$env:APP_ENV="development"
$env:LOCAL_PREVIEW="true"
$env:VITE_LOCAL_PREVIEW="true"
$env:REDIS_URL=""
$env:MSG91_AUTH_KEY=""
$env:DIGILOCKER_MODE="sandbox"
$env:ATTACHMENT_STORAGE="local"
if (!$env:EXPORT_DEMO_TRACES) { $env:EXPORT_DEMO_TRACES="false" }
if (!$env:PUBLIC_DEMO_TRACES) { $env:PUBLIC_DEMO_TRACES="false" }
$env:AUTH_PROVIDER="legacy"
$env:APPROVED_DATA_DIR=""
$env:APPROVED_MODEL_VALIDATED="false"
$env:EXPORT_PRIVATE_TRACES="false"
$env:GRIEVANCE_DATA_DIR=""
if (!$env:LLM_PROVIDER) { $env:LLM_PROVIDER="heuristic" }
if (!$env:LOCAL_ASR_URL) { $env:LOCAL_ASR_URL="" }
$env:LANGSMITH_TRACING="false"
$env:LANGCHAIN_TRACING_V2="false"
$env:VITE_API_BASE_URL="http://127.0.0.1:8000/api/v1"
Push-Location backend
try {
    if (!(Test-Path ".venv/Scripts/python.exe")) {
        if (!$PythonBin) {
            $pythonRoot = Join-Path $env:LOCALAPPDATA "Programs/Python"
            $installed = Get-ChildItem -LiteralPath $pythonRoot -Directory -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending
            $candidates = @($installed | ForEach-Object { Join-Path $_.FullName "python.exe" }) +
                @(Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
            $PythonBin = $candidates | Where-Object {
                (Test-Path -LiteralPath $_) -and $_ -notlike "*WindowsApps*"
            } | Select-Object -First 1
        }
        if ($PythonBin) {
            & $PythonBin -m venv .venv
        } else {
            py -3.12 -m venv .venv
        }
        if ($LASTEXITCODE -ne 0) { throw "Set AAPLA_PYTHON_BIN to a working Python 3.12 or newer executable." }
    }
    $python=(Resolve-Path ".venv/Scripts/python.exe").Path
    & $python -m pip install -r requirements.txt -c requirements.lock
    if ($LASTEXITCODE -ne 0) { throw "Backend installation failed." }
    $env:JWT_SECRET_KEY=(& $python -c "import secrets; print(secrets.token_hex(32))")
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
    $server=Start-Process -FilePath $python -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000" -NoNewWindow -PassThru
} finally { Pop-Location }
try {
    $ready=$false
    for ($i=0;$i -lt 90;$i++) {
        try { if ((Invoke-WebRequest "http://127.0.0.1:8000/ready" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { $ready=$true; break } } catch {}
        if ($server.HasExited) { throw "API stopped." }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw "API readiness check failed." }
    Set-Location frontend
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "Frontend installation failed." }
    Write-Host "Open http://127.0.0.1:5173/"
    npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
} finally { Stop-Process -Id $server.Id -ErrorAction SilentlyContinue }
