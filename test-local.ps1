param(
    [string]$Modulo   = "",
    [switch]$Verbose,
    [switch]$Cobertura
)

$ErrorActionPreference = "Continue"
$ROOT    = $PSScriptRoot
$BACKEND = Join-Path $ROOT "backend"

function Write-Ok   { param($msg) Write-Host "  [OK] $msg" -ForegroundColor Green  }
function Write-Info { param($msg) Write-Host "  [..] $msg" -ForegroundColor Cyan   }
function Write-Err  { param($msg) Write-Host "  [XX] $msg" -ForegroundColor Red    }

function Get-Python {
    $candidates = @(
        "C:\Users\maick.souza\AppData\Local\Programs\Python\Python310\python.exe",
        "C:\Python310\python.exe",
        "C:\Python311\python.exe",
        "C:\Python312\python.exe",
        "python",
        "python3"
    )
    foreach ($c in $candidates) {
        try {
            $ver = (& $c --version 2>&1).ToString()
            if ($ver -match "Python 3\.(10|11|12|13)") { return $c }
        } catch {}
    }
    return $null
}

Write-Host ""
Write-Host "  AfiliadoIA - Executando Testes" -ForegroundColor Magenta
Write-Host ""

$PYTHON = Get-Python
if (-not $PYTHON) { Write-Err "Python 3.10+ nao encontrado."; exit 1 }
Write-Ok "Python: $((& $PYTHON --version 2>&1).ToString())"

$env:DATABASE_URL          = "sqlite+aiosqlite:///:memory:"
$env:DATABASE_URL_SYNC     = "sqlite:///:memory:"
$env:JWT_SECRET_KEY        = "test-secret-key-for-tests-only-32chars!!"
$env:ENCRYPTION_KEY        = "dGVzdC1lbmNyeXB0aW9uLWtleS0zMmJ5dGVzISE="
$env:STRIPE_SECRET_KEY     = "sk_test_fake"
$env:STRIPE_WEBHOOK_SECRET = "whsec_fake"
$env:STRIPE_PUBLISHABLE_KEY= "pk_test_fake"
$env:GEMINI_API_KEY        = "fake-gemini-key"
$env:REDIS_URL             = "redis://localhost:6379/0"
$env:CELERY_BROKER_URL     = "redis://localhost:6379/1"
$env:CELERY_RESULT_BACKEND = "redis://localhost:6379/2"

if ($Cobertura) {
    $cov = (& $PYTHON -c "import pytest_cov; print('ok')" 2>&1).ToString().Trim()
    if ($cov -ne "ok") {
        Write-Info "Instalando pytest-cov..."
        & $PYTHON -m pip install pytest-cov --quiet
    }
}

Push-Location $BACKEND

$args = @("testes/")
if ($Modulo) {
    $args = $Modulo -split "," | ForEach-Object { "testes/test_$($_.Trim()).py" }
}
if ($Verbose) { $args += "-v" } else { $args += "-q" }
$args += "--tb=short"
if ($Cobertura) { $args += "--cov=app"; $args += "--cov-report=html:htmlcov"; $args += "--cov-report=term-missing" }

Write-Info "Executando: python -m pytest $($args -join ' ')"
Write-Host ""

$t0 = Get-Date
& $PYTHON -m pytest @args
$code = $LASTEXITCODE
$dur  = ((Get-Date) - $t0).TotalSeconds

Pop-Location

Write-Host ""
if ($code -eq 0) {
    Write-Ok "Todos os testes passaram! ($([math]::Round($dur,1))s)"
    if ($Cobertura) {
        $html = Join-Path $BACKEND "htmlcov\index.html"
        Write-Ok "Cobertura: $html"
        Start-Process $html
    }
} else {
    Write-Err "Alguns testes falharam (exit: $code)"
}
Write-Host ""
exit $code
