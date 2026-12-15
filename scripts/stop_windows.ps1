<#
.SYNOPSIS
    Stop FinAlly (Windows PowerShell).

.DESCRIPTION
    Stops and removes the "finally" container if it exists. The "finally-data"
    volume is NOT removed, so the database persists. Safe to run repeatedly.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$Container = 'finally'
$Volume = 'finally-data'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'docker is not installed or not on PATH.'
}

# Windows PowerShell 5.1 turns native stderr into terminating errors when
# $ErrorActionPreference is 'Stop', so relax it around the docker calls.
$ErrorActionPreference = 'Continue'

docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) {
    docker stop $Container *> $null
    docker rm $Container *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Could not remove the $Container container."
        exit 1
    }
    Write-Host "FinAlly stopped. Data is kept in the $Volume volume."
}
else {
    Write-Host 'FinAlly is not running.'
}
