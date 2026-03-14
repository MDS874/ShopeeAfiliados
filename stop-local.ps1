param([switch]$LimparBanco)

$ROOT = $PSScriptRoot

function Write-Ok   { param($msg) Write-Host "  [OK] $msg" -ForegroundColor Green  }
function Write-Info { param($msg) Write-Host "  [..] $msg" -ForegroundColor Cyan   }
function Write-Warn { param($msg) Write-Host "  [!!] $msg" -ForegroundColor Yellow }

Write-Host ""
Write-Host "  AfiliadoIA - Parando ambiente local..." -ForegroundColor Magenta
Write-Host ""

Write-Info "Parando uvicorn (API)..."
$portProc = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($portProc) {
    $portProc | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Write-Ok "Processo na porta 8000 encerrado"
} else { Write-Warn "Nenhum processo na porta 8000" }

Write-Info "Parando frontend Vite (porta 5173)..."
$vite = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if ($vite) {
    $vite | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Write-Ok "Frontend Vite encerrado"
} else { Write-Warn "Frontend Vite nao estava rodando" }

Write-Info "Parando containers Docker..."
if ($LimparBanco) {
    Write-Warn "-LimparBanco: dados do PostgreSQL serao apagados!"
    & docker-compose -f (Join-Path $ROOT "docker-compose.yml") down -v 2>&1 | Out-Null
    Write-Ok "Containers parados e volumes removidos"
} else {
    & docker-compose -f (Join-Path $ROOT "docker-compose.yml") stop banco cache 2>&1 | Out-Null
    Write-Ok "Containers parados (dados preservados)"
    Write-Host "     Use -LimparBanco para apagar os dados do banco." -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "  Ambiente encerrado." -ForegroundColor Magenta
Write-Host ""
