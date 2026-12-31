param([string]$PythonBin = $env:AAPLA_PYTHON_BIN)

$ErrorActionPreference = "Stop"
$previousKey = $env:GEMINI_API_KEY
$previousFlag = $env:ENABLE_GEMINI_LIVE_DEMO

try {
    if ([string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY)) {
        $hiddenKey = Read-Host "Gemini API key" -AsSecureString
        try {
            $env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $hiddenKey).Password
        } finally {
            $hiddenKey.Dispose()
        }
        if ([string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY)) {
            throw "A Gemini API key is required for the voice preview."
        }
    }

    $env:ENABLE_GEMINI_LIVE_DEMO = "true"
    & (Join-Path $PSScriptRoot "preview.ps1") -PythonBin $PythonBin
} finally {
    $env:GEMINI_API_KEY = $previousKey
    $env:ENABLE_GEMINI_LIVE_DEMO = $previousFlag
}
