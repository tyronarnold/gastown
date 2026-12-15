<#
.SYNOPSIS
    Start FinAlly in Docker (Windows PowerShell).

.DESCRIPTION
    Creates .env from .env.example if it is missing, builds the "finally" image
    if it does not exist (or when -Build is given), replaces any existing
    "finally" container, and runs a new one with the "finally-data" volume.
    Safe to run repeatedly; the database volume is always kept.

.PARAMETER Build
    Rebuild the image even if it already exists.

.PARAMETER NoOpen
    Do not open the browser once the app is up.

.EXAMPLE
    .\scripts\start_windows.ps1
    .\scripts\start_windows.ps1 -Build -NoOpen
#>
[CmdletBinding()]
param(
    [switch]$Build,
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'

$Image = 'finally'
$Container = 'finally'
$Volume = 'finally-data'
$Port = if ($env:FINALLY_PORT) { $env:FINALLY_PORT } else { '8000' }
$Url = "http://localhost:$Port"

# Runs docker with its output discarded and reports whether it succeeded.
# Windows PowerShell 5.1 turns native stderr into terminating errors when
# $ErrorActionPreference is 'Stop', so relax it for these calls. These are
# simple functions (no param block) so flags such as -t/-d/-v pass straight
# through to docker in $args instead of being bound as PowerShell parameters.
function Test-Docker {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker @args *> $null
        return ($LASTEXITCODE -eq 0)
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

# Runs docker with its output shown and stops the script if it fails.
function Invoke-Docker {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker @args
        if ($LASTEXITCODE -ne 0) {
            throw "docker $($args -join ' ') failed with exit code $LASTEXITCODE"
        }
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

# Run from the project root so .env, .env.example and the Dockerfile resolve.
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'docker is not installed or not on PATH. Install Docker Desktop: https://www.docker.com/products/docker-desktop/'
}
if (-not (Test-Docker info)) {
    Write-Error 'Cannot reach the Docker daemon. Start Docker Desktop and try again.'
}

if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host 'Created .env from .env.example.'
    Write-Warning 'OPENROUTER_API_KEY is empty - the AI chat will not work until you set it in .env (prices, trading and the portfolio work without it).'
}

if ($Build -or -not (Test-Docker image inspect $Image)) {
    Write-Host "Building the $Image image (this takes a few minutes the first time)..."
    Invoke-Docker build -t $Image .
}

# Replace any existing container (running or stopped); the volume is untouched.
if (Test-Docker container inspect $Container) {
    Write-Host "Replacing existing $Container container..."
    Test-Docker stop $Container | Out-Null
    Invoke-Docker rm $Container | Out-Null
}

Invoke-Docker run -d --name $Container -v "${Volume}:/app/db" -p "${Port}:8000" --env-file .env $Image | Out-Null

# HttpClient rather than Invoke-WebRequest: in Windows PowerShell 5.1,
# Invoke-WebRequest's progress rendering can stall the loop indefinitely.
Add-Type -AssemblyName System.Net.Http
$http = New-Object System.Net.Http.HttpClient
$http.Timeout = [TimeSpan]::FromSeconds(2)

Write-Host -NoNewline 'Waiting for FinAlly to start'
$ready = $false
try {
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $response = $http.GetAsync("$Url/api/health").GetAwaiter().GetResult()
            if ($response.IsSuccessStatusCode) {
                $ready = $true
                break
            }
        }
        catch {
            # Not listening yet (connection refused/reset or timeout); retry.
        }
        Write-Host -NoNewline '.'
        Start-Sleep -Seconds 1
    }
}
finally {
    $http.Dispose()
}
Write-Host ''

if ($ready) {
    Write-Host "FinAlly is running at $Url"
}
else {
    Write-Host "FinAlly was started but is not answering yet at $Url"
    Write-Host "Check the logs with: docker logs $Container"
}
Write-Host 'Stop it with: .\scripts\stop_windows.ps1 (your data is kept)'

if ($ready -and -not $NoOpen) {
    Start-Process $Url
}
