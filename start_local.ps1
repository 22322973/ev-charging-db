[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8050,
    [string]$MySqlDir,
    [switch]$OpenEdge
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$settingsFile = Join-Path $root '.local-mysql\app.env'
$instanceFile = Join-Path $root '.local-mysql\instance.json'
$dataDirectory = Join-Path $root '.local-mysql\data'
$mainFile = Join-Path $root 'main.py'
$logDirectory = Join-Path $root '.local-run'
$url = "http://127.0.0.1:$Port"

foreach ($file in @($python, $settingsFile, $instanceFile, $mainFile)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "Local startup requires the existing file $file"
    }
}
if (-not (Test-Path -LiteralPath $dataDirectory -PathType Container)) {
    throw 'The existing MySQL data directory is missing. Startup stopped before initialization.'
}
if ($Port -eq 43306) {
    throw 'Port 43306 belongs to the local MySQL instance. Choose a different web port.'
}

$variables = @(
    'APP_ENV_FILE', 'APP_ENV', 'APP_READ_ONLY', 'PORT', 'SECRET_KEY',
    'DB_HOST', 'DB_PORT', 'DB_USER', 'DB_PASSWORD', 'DB_NAME', 'DB_SSL_CA', 'DB_SSL_SERVER_NAME'
)
$previous = @{}
$owner = $null
$web = $null

Push-Location -LiteralPath $root
try {
    foreach ($name in $variables) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    $env:APP_ENV_FILE = $settingsFile
    $env:PORT = "$Port"

    $preflight = @'
from config import settings

config = settings()
mysql = config["MYSQL"]
if (mysql["host"], mysql["port"], mysql["database"], mysql["user"], config["APP_ENV"]) != (
    "127.0.0.1", 43306, "ev_charging_local", "ev_local_app", "development"
):
    raise SystemExit("Local startup requires the existing loopback demo database configuration.")
'@
    $preflight | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Local configuration check failed.' }

    $connections = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($connections.Count) {
        $listeners = @($connections | Select-Object -ExpandProperty OwningProcess -Unique)
        if ($listeners.Count -eq 1) {
            $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $($listeners[0])"
        }
        if (-not $owner -or $owner.Name -ne 'python.exe' -or
            $owner.CommandLine -notmatch [regex]::Escape('"' + $mainFile + '"') -or
            @($connections | Where-Object LocalAddress -ne '127.0.0.1').Count) {
            throw "Port $Port is already in use by another process. Use -Port to choose a different port."
        }
    }

    $databaseArgs = @('scripts/local_db.py', 'start')
    if ($MySqlDir) { $databaseArgs += @('--mysql-dir', $MySqlDir) }
    & $python @databaseArgs
    if ($LASTEXITCODE -ne 0) { throw 'The existing MySQL instance did not start.' }
    & $python -m scripts.verify_connection
    if ($LASTEXITCODE -ne 0) { throw 'The application database connection check failed.' }

    if (-not $owner) {
        New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
        $stdout = Join-Path $logDirectory "web-$Port-$stamp.out.log"
        $stderr = Join-Path $logDirectory "web-$Port-$stamp.err.log"
        $web = Start-Process -FilePath $python -ArgumentList ('"' + $mainFile + '"') `
            -WorkingDirectory $root -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    }

    $healthy = $false
    $deadline = (Get-Date).AddSeconds(25)
    do {
        try {
            $health = Invoke-RestMethod -Uri "$url/health" -TimeoutSec 2
            $healthy = $health.status -eq 'ok'
        } catch {
            $healthy = $false
        }
        if (-not $healthy) {
            if ($web -and $web.HasExited) { break }
            Start-Sleep -Milliseconds 300
        }
    } until ($healthy -or (Get-Date) -ge $deadline)
    if (-not $healthy) {
        throw "The web server did not become healthy. Check $logDirectory for new logs."
    }
    $login = Invoke-WebRequest -UseBasicParsing -Uri "$url/login" -TimeoutSec 5
    if ($login.StatusCode -ne 200 -or $login.Content -notmatch 'name="csrf_token"') {
        throw 'The login page did not return the expected sign-in form.'
    }
    Write-Output "Application ready at $url/ (health and login verified)."
    Write-Output 'Local demo logins are in .local-mysql/demo-users.json.'
} finally {
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
    Pop-Location
}

if ($OpenEdge) {
    $edge = Get-Command msedge.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
    if (-not $edge) {
        $edge = @(${env:ProgramFiles(x86)}, $env:ProgramFiles) |
            Where-Object { $_ } |
            ForEach-Object { Join-Path $_ 'Microsoft\Edge\Application\msedge.exe' } |
            Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
            Select-Object -First 1
    }
    if (-not $edge) { throw 'The application is ready, but Microsoft Edge could not be located.' }
    Start-Process -FilePath $edge -ArgumentList "$url/login"
}
