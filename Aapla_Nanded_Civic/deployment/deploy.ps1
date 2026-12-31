param([switch]$Core)
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($Core) { python deployment/preflight.py --core } else { python deployment/preflight.py }
if ($LASTEXITCODE -ne 0) { throw "Preflight failed" }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "Invalid compose configuration" }
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "Compose deployment failed" }
$domain=(Get-Content .env | Where-Object { $_ -like "PUBLIC_DOMAIN=*" } | Select-Object -First 1).Substring(14)
for ($i=0; $i -lt 90; $i++) {
  try { Invoke-WebRequest -Uri "https://$domain/ready" -TimeoutSec 8 | Out-Null; docker compose ps; Write-Host "HTTPS readiness passed; complete live acceptance."; exit 0 } catch { Start-Sleep -Seconds 5 }
}
docker compose ps
throw "HTTPS readiness failed."
