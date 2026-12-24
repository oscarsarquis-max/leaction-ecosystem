<#
.SYNOPSIS
  Publica backend + frontend do Chamelleon na EC2 (rsync via SCP).

.EXAMPLE
  .\scripts\deploy\02-deploy-app.ps1

.NOTES
  Nao substitui /opt/chamelleon/backend/.env.
  O e-mail de producao depende de AWS_SES_REGION e CHAMELLEON_EMAIL_FROM nesse arquivo.
  Veja a secao Deploy do README.
#>
[CmdletBinding()]
param(
    [string]$ServerHost,
    [string]$KeyFile,
    [switch]$PackageOnly
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../../infra/aws/_config.ps1')

$cfg = $script:ChamelleonAws
$RepoRoot = Get-ChamelleonRepoRoot
$StateFile = Join-Path $RepoRoot 'infra/aws/state.json'
if (-not $KeyFile) { $KeyFile = $cfg.KeyFile }

function New-ChamelleonBenchmarkPackage {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    $source = Join-Path $RepoRoot 'infra/data/benchmarks'
    $sums = Join-Path $source 'SHA256SUMS'
    if (-not (Test-Path $sums)) {
        throw "SHA256SUMS ausente em $source"
    }
    foreach ($line in Get-Content -Path $sums) {
        if ($line -notmatch '^([0-9a-fA-F]{64})\s+(.+)$') { continue }
        $expected = $Matches[1].ToLower()
        $relative = $Matches[2].Trim() -replace '/', '\'
        $file = Join-Path $source $relative
        if (-not (Test-Path $file)) {
            throw "Arquivo da baseline ausente: $relative"
        }
        $actual = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLower()
        if ($actual -ne $expected) {
            throw "SHA256 nao confere para $relative"
        }
    }
    if (Test-Path $Destination) {
        Remove-Item -LiteralPath $Destination -Recurse -Force
    }
    New-Item -ItemType Directory -Path $Destination | Out-Null
    Copy-Item -Path (Join-Path $source '*') -Destination $Destination -Recurse -Force
    $sumsDest = Join-Path $Destination 'SHA256SUMS'
    $sumsText = [System.IO.File]::ReadAllText($sumsDest) -replace "`r`n", "`n" -replace "`r", "`n"
    if (-not $sumsText.EndsWith("`n")) { $sumsText += "`n" }
    [System.IO.File]::WriteAllText($sumsDest, $sumsText, [System.Text.UTF8Encoding]::new($false))
    return $Destination
}

$packageDir = Join-Path $env:TEMP 'chamelleon-benchmarks-package'
New-ChamelleonBenchmarkPackage -RepoRoot $RepoRoot -Destination $packageDir | Out-Null
if ($PackageOnly) {
    if (-not (Test-Path $KeyFile)) {
        throw "Chave SSH nao encontrada: $KeyFile"
    }
    Write-Host "Pacote da baseline conferido em $packageDir" -ForegroundColor Green
    Write-Host "Chave SSH encontrada: $KeyFile"
    Write-Host "Nada foi enviado."
    return
}

if (-not $ServerHost -and (Test-Path $StateFile)) {
    $state = Get-Content $StateFile | ConvertFrom-Json
    $ServerHost = $state.public_ip
}
if (-not $ServerHost) {
    throw "Informe -ServerHost ou rode 01-provision-ec2.ps1 primeiro."
}
if (-not (Test-Path $KeyFile)) {
    throw "Chave SSH nao encontrada: $KeyFile"
}

$sshOpts = @('-o', 'StrictHostKeyChecking=accept-new')
$remote = "ubuntu@$ServerHost"
$appRoot = $cfg.AppRoot

Write-Host "`n==> Deploy Chamelleon -> $ServerHost" -ForegroundColor Cyan

# Build frontend local
Write-Host "Build frontend..." -ForegroundColor Yellow
Push-Location (Join-Path $RepoRoot 'frontend')
if (-not (Test-Path 'node_modules')) { npm ci }
npm run build
Pop-Location

# Sync codigo (exclui venv, node_modules)
Write-Host "Enviando arquivos..." -ForegroundColor Yellow
$exclude = @('node_modules', '.venv', '__pycache__', '.git', 'dist')
$backendSrc = Join-Path $RepoRoot 'backend'
$frontendSrc = Join-Path $RepoRoot 'frontend'

scp @sshOpts -i $KeyFile -r `
    (Join-Path $backendSrc 'app') `
    (Join-Path $backendSrc 'run.py') `
    (Join-Path $backendSrc 'requirements.txt') `
    "${remote}:${appRoot}/backend/"

scp @sshOpts -i $KeyFile -r `
    (Join-Path $frontendSrc 'dist') `
    "${remote}:${appRoot}/frontend/"

scp @sshOpts -i $KeyFile -r `
    (Join-Path $backendSrc 'scripts') `
    "${remote}:${appRoot}/backend/"

ssh @sshOpts -i $KeyFile $remote "mkdir -p ${appRoot}/infra/data/benchmarks ${appRoot}/infra/aws/systemd"
scp @sshOpts -i $KeyFile -r "$packageDir/." "${remote}:${appRoot}/infra/data/benchmarks/"
$systemdSrc = Join-Path $RepoRoot 'infra/aws/systemd'
if (Test-Path $systemdSrc) {
    scp @sshOpts -i $KeyFile -r "$systemdSrc/." "${remote}:${appRoot}/infra/aws/systemd/"
}
Write-Host "Conferindo SHA256SUMS no servidor antes da subida..." -ForegroundColor Yellow
ssh @sshOpts -i $KeyFile $remote "cd ${appRoot}/infra/data/benchmarks && sha256sum -c SHA256SUMS"
if ($LASTEXITCODE -ne 0) {
    throw "SHA256 da baseline no servidor nao confere. A subida foi cancelada."
}

$remoteScriptLocal = Join-Path $RepoRoot 'infra/aws/remote-deploy.sh'
$remoteScriptUnix = Join-Path $env:TEMP 'chamelleon-deploy-unix.sh'
$scriptContent = (Get-Content -Path $remoteScriptLocal -Raw) -replace "`r`n", "`n"
[System.IO.File]::WriteAllText($remoteScriptUnix, $scriptContent, [System.Text.UTF8Encoding]::new($false))
scp @sshOpts -i $KeyFile $remoteScriptUnix "${remote}:/tmp/chamelleon-deploy.sh"
ssh @sshOpts -i $KeyFile $remote "chmod +x /tmp/chamelleon-deploy.sh && bash /tmp/chamelleon-deploy.sh"

Write-Host "`n==> Deploy concluido (dados preservados, sem seed/reset)" -ForegroundColor Green
Write-Host "  https://$($cfg.Domain)"
Write-Host "  Nao executar seed em producao salvo pedido explicito."
