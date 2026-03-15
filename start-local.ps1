param(
    [switch]$SemFrontend,
    [switch]$SemWorker,
    [switch]$Resetar
)

$ErrorActionPreference = "Stop"
$ROOT     = $PSScriptRoot
$BACKEND  = Join-Path $ROOT "backend"
$FRONTEND = Join-Path $ROOT "frontend"
$ENV_FILE = Join-Path $ROOT ".env"

function Write-Ok   { param($msg) Write-Host "  [OK] $msg" -ForegroundColor Green  }
function Write-Info { param($msg) Write-Host "  [..] $msg" -ForegroundColor Cyan   }
function Write-Warn { param($msg) Write-Host "  [!!] $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "  [XX] $msg" -ForegroundColor Red    }

function Write-Banner {
    Write-Host ""
    Write-Host "  ======================================" -ForegroundColor Magenta
    Write-Host "       AfiliadoIA - Start Local"         -ForegroundColor Magenta
    Write-Host "  ======================================" -ForegroundColor Magenta
    Write-Host ""
}

function Get-Python {
    $candidates = @(
        (Join-Path $ROOT   ".venv\Scripts\python.exe"),
        (Join-Path $BACKEND ".venv\Scripts\python.exe"),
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

function Test-Node {
    try { $null = (& node --version 2>&1); return $true } catch { return $false }
}

function Load-DotEnv {
    param($path)
    Get-Content $path | ForEach-Object {
        $line = $_.Trim()
        if ($line -and ($line -notmatch "^#") -and ($line -match "^([^=]+)=(.*)$")) {
            [System.Environment]::SetEnvironmentVariable($Matches[1].Trim(), $Matches[2].Trim(), "Process")
        }
    }
}

function Ensure-EnvFile {
    param($python)
    if (Test-Path $ENV_FILE) { Write-Ok ".env ja existe"; return }
    Write-Warn ".env nao encontrado - gerando automaticamente..."
    $jwtKey = (& $python -c "import secrets; print(secrets.token_hex(32))").ToString().Trim()
    $encKey = (& $python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())").ToString().Trim()
    $scraperKey = (& $python -c "import secrets; print(secrets.token_hex(32))").ToString().Trim()
    $lines = @(
        "DATABASE_URL=postgresql+psycopg://afiliadoia:afiliadoia_senha@localhost:5433/afiliadoia",
        "DATABASE_URL_SYNC=postgresql+psycopg://afiliadoia:afiliadoia_senha@localhost:5433/afiliadoia",
        "DB_USER=afiliadoia",
        "DB_PASSWORD=afiliadoia_senha",
        "REDIS_URL=redis://localhost:6379/0",
        "CELERY_BROKER_URL=redis://localhost:6379/1",
        "CELERY_RESULT_BACKEND=redis://localhost:6379/2",
        "GEMINI_API_KEY=PREENCHER",
        "STRIPE_SECRET_KEY=sk_test_PREENCHER",
        "STRIPE_WEBHOOK_SECRET=whsec_local_apenas_dev",
        "STRIPE_PUBLISHABLE_KEY=pk_test_PREENCHER",
        "STRIPE_PRICE_ID_STARTER=price_starter",
        "STRIPE_PRICE_ID_PRO=price_pro",
        "STRIPE_PRICE_ID_BUSINESS=price_business",
        "JWT_SECRET_KEY=$jwtKey",
        "JWT_ALGORITHM=HS256",
        "JWT_EXPIRATION_MINUTES=1440",
        "ENCRYPTION_KEY=$encKey",
        "EVOLUTION_API_BASE_URL=http://localhost:8080",
        "DOCKER_NETWORK=afiliadoia_rede",
        "ADMIN_EMAIL=admin@localhost.dev",
        "ADMIN_2FA_SECRET=",
        "SCRAPER_URL=http://localhost:9000",
        "SCRAPER_API_KEY=$scraperKey",
        "AMBIENTE=development",
        "LOG_LEVEL=INFO",
        "CORS_ORIGINS=http://localhost:3000,http://localhost:5173",
        "SMTP_HOST=smtp.gmail.com",
        "SMTP_PORT=587",
        "SMTP_USER=",
        "SMTP_PASSWORD=",
        "EMAIL_REMETENTE=noreply@afiliadoia.com"
    )
    # Escrever sem BOM (Set-Content UTF8 no PowerShell 5.1 adiciona BOM que quebra parsers)
    $envText = $lines -join "`n"
    [System.IO.File]::WriteAllText($ENV_FILE, $envText, (New-Object System.Text.UTF8Encoding $false))
    Write-Ok ".env criado: $ENV_FILE"
    Write-Warn "Edite o .env e preencha GEMINI_API_KEY e as chaves Stripe."
}

function Check-Prerequisites {
    param($python)
    $prevEA = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    Write-Info "Verificando pre-requisitos..."
    $dockerOk = $false
    try {
        $null = (& docker info 2>&1)
        $dockerOk = ($LASTEXITCODE -eq 0)
    } catch {}
    if ($dockerOk) { Write-Ok "Docker: disponivel" }
    else { Write-Err "Docker nao encontrado ou nao esta rodando."; $ErrorActionPreference = $prevEA; exit 1 }
    if (-not $python) { Write-Err "Python 3.10+ nao encontrado."; $ErrorActionPreference = $prevEA; exit 1 }
    Write-Ok "Python: $((& $python --version 2>&1).ToString())"
    $checkPkg = (& $python -c "import fastapi, sqlalchemy, celery; print('ok')" 2>&1).ToString().Trim()
    if ($checkPkg -ne "ok") {
        Write-Info "Instalando dependencias Python..."
        & $python -m pip install -r (Join-Path $BACKEND "requirements.txt") --quiet 2>&1 | Out-Null
        Write-Ok "Dependencias instaladas"
    } else { Write-Ok "Dependencias Python: OK" }
    if (-not $SemFrontend) {
        if (Test-Node) { Write-Ok "Node.js: $((& node --version 2>&1).ToString())" }
        else { Write-Warn "Node.js nao encontrado - frontend nao sera iniciado."; $script:SemFrontend = $true }
    }
    $ErrorActionPreference = $prevEA
}

function Start-Infra {
    Write-Info "Iniciando PostgreSQL e Redis via Docker..."
    $prevEA = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    if ($Resetar) {
        Write-Warn "-Resetar: removendo volumes do banco..."
        & docker-compose -f (Join-Path $ROOT "docker-compose.yml") down -v --remove-orphans 2>&1 | Out-Null
    }
    & docker-compose -f (Join-Path $ROOT "docker-compose.yml") up -d banco cache scraper 2>&1 | Out-Null
    $ErrorActionPreference = $prevEA
    Write-Info "Aguardando PostgreSQL..."
    for ($i = 1; $i -le 30; $i++) {
        $s = (& docker inspect --format "{{.State.Health.Status}}" afiliadoia_banco 2>&1).ToString().Trim()
        if ($s -eq "healthy") { Write-Ok "PostgreSQL: pronto"; break }
        if ($i -eq 30) { Write-Err "PostgreSQL demorou demais."; exit 1 }
        Write-Host "     Aguardando... ($i/30)" -ForegroundColor DarkGray
        Start-Sleep 2
    }
    $ok = $false
    for ($i = 1; $i -le 15; $i++) {
        if ((& docker exec afiliadoia_cache redis-cli ping 2>&1).ToString().Trim() -eq "PONG") { $ok = $true; break }
        Start-Sleep 1
    }
    if ($ok) { Write-Ok "Redis: pronto" } else { Write-Warn "Redis pode nao estar respondendo." }

    # Aguarda o scraper
    Write-Info "Aguardando Scraper Service..."
    $prevEA2 = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    for ($i = 1; $i -le 30; $i++) {
        $sc = (& docker inspect --format "{{.State.Health.Status}}" afiliadoia_scraper 2>&1).ToString().Trim()
        if ($sc -eq "healthy") { Write-Ok "Scraper Service: pronto (porta 9000)"; break }
        if ($i -eq 30) { Write-Warn "Scraper demorou - continuando mesmo assim." }
        Write-Host "     Aguardando scraper... ($i/30)" -ForegroundColor DarkGray
        Start-Sleep 2
    }
    $ErrorActionPreference = $prevEA2
    $env:SCRAPER_URL = "http://localhost:9000"
}

function Run-Migrations {
    param($python)
    Write-Info "Aplicando migracoes Alembic..."
    Push-Location $BACKEND
    $prevEA = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try {
        & $python -m alembic upgrade head 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Warn "Alembic retornou erro - migracoes podem ja estar aplicadas." }
        else { Write-Ok "Migracoes aplicadas" }
    } finally { $ErrorActionPreference = $prevEA; Pop-Location }
}

function Open-NewWindow {
    param($titulo, $comando)
    try {
        Start-Process wt -ArgumentList "new-tab --title `"$titulo`" powershell -NoExit -Command `"$comando`"" -ErrorAction SilentlyContinue
        return
    } catch {}
    Start-Process powershell -ArgumentList "-NoExit -Command `"$comando`"" -WindowStyle Normal
}

function Start-Backend {
    param($python)
    Write-Info "Iniciando backend FastAPI (via run.py - WindowsSelectorEventLoopPolicy)..."
    $cmd = "Set-Location '$BACKEND'; Write-Host '=== AfiliadoIA API ===' -ForegroundColor Cyan; & '$python' run.py"
    Open-NewWindow "AfiliadoIA API" $cmd
    Start-Sleep 3
    Write-Ok "Backend    -> http://localhost:8000"
    Write-Ok "Swagger    -> http://localhost:8000/docs"
}

function Start-Worker {
    param($python)
    if ($SemWorker) { return }
    Write-Info "Iniciando worker Celery..."
    $cmd = "Set-Location '$BACKEND'; Write-Host '=== AfiliadoIA Worker ===' -ForegroundColor Yellow; & '$python' -m celery -A app.worker worker --loglevel=info --concurrency=2 --pool=solo"
    Open-NewWindow "AfiliadoIA Worker" $cmd
    Write-Ok "Worker Celery iniciado"
}

function Start-Frontend {
    if ($SemFrontend) { return }
    Write-Info "Iniciando frontend React..."
    $prevEA = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    if (-not (Test-Path (Join-Path $FRONTEND "node_modules"))) {
        Write-Info "Instalando dependencias npm..."
        Push-Location $FRONTEND; & npm install --silent 2>&1 | Out-Null; Pop-Location
        Write-Ok "npm install concluido"
    }
    $ErrorActionPreference = $prevEA
    $cmd = "Set-Location '$FRONTEND'; Write-Host '=== AfiliadoIA Frontend ===' -ForegroundColor Green; npm run dev"
    Open-NewWindow "AfiliadoIA Frontend" $cmd
    Start-Sleep 2
    Write-Ok "Frontend   -> http://localhost:5173"
}

function Write-Summary {
    Write-Host ""
    Write-Host "  =============================================" -ForegroundColor Magenta
    Write-Host "       Sistema iniciado com sucesso!"            -ForegroundColor Magenta
    Write-Host "  =============================================" -ForegroundColor Magenta
    Write-Host "  API (Swagger)  -> http://localhost:8000/docs"  -ForegroundColor White
    if (-not $SemFrontend) { Write-Host "  Frontend       -> http://localhost:5173" -ForegroundColor White }
    Write-Host "  Scraper Docs   -> http://localhost:9000/docs"  -ForegroundColor White
    Write-Host "  PostgreSQL     -> localhost:5433"              -ForegroundColor White
    Write-Host "  Redis          -> localhost:6379"              -ForegroundColor White
    Write-Host "  Para parar:    .\stop-local.ps1"               -ForegroundColor DarkGray
    Write-Host "  Para testar:   .\test-local.ps1"               -ForegroundColor DarkGray
    Write-Host "  =============================================" -ForegroundColor Magenta
    Write-Host ""
}

# MAIN
Write-Banner
$PYTHON = Get-Python
Ensure-EnvFile $PYTHON
Load-DotEnv $ENV_FILE
$env:DATABASE_URL          = "postgresql+psycopg://afiliadoia:afiliadoia_senha@localhost:5433/afiliadoia"
$env:DATABASE_URL_SYNC     = "postgresql+psycopg://afiliadoia:afiliadoia_senha@localhost:5433/afiliadoia"
$env:REDIS_URL             = "redis://localhost:6379/0"
$env:CELERY_BROKER_URL     = "redis://localhost:6379/1"
$env:CELERY_RESULT_BACKEND = "redis://localhost:6379/2"
$env:SCRAPER_URL           = "http://localhost:9000"
Check-Prerequisites $PYTHON
Start-Infra
Run-Migrations $PYTHON
Start-Backend $PYTHON
Start-Worker $PYTHON
Start-Frontend
Write-Summary
