param(
    [switch]$Build
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Dang khoi dong MoMo AgentShield (FE + BE + PostgreSQL + TLS)..." -ForegroundColor Cyan

if ($Build) {
    docker compose up --build -d --wait
} else {
    docker compose up -d --wait
}

$url = "https://localhost:8443"
Write-Host ""
Write-Host "======================================================" -ForegroundColor Green
Write-Host "  MoMo AgentShield da san sang!" -ForegroundColor Green
Write-Host "  Mo ung dung:  $url" -ForegroundColor Yellow
Write-Host "  API Swagger:  $url/docs" -ForegroundColor Gray
Write-Host "======================================================" -ForegroundColor Green
Write-Host ""
