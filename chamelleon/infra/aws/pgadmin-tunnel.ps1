<#
.SYNOPSIS
  Túnel SSH para o Postgres da EC2 do Chamelleon (pgAdmin / DBeaver).

.DESCRIPTION
  O Postgres do Chamelleon fica na própria EC2, em 127.0.0.1:5432.
  Este túnel abre localhost:5435 até esse Postgres.

.EXAMPLE
  .\infra\aws\pgadmin-tunnel.ps1
  # pgAdmin: localhost:5435, DB chamelleon ou diario-obra, user chamelleon
#>
[CmdletBinding()]
param(
    [string]$ServerIp = '18.227.125.118',
    [string]$KeyFile = 'C:\Projetos\Chaves\chamelleon-deploy-ed25519',
    [int]$LocalPort = 5435
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $KeyFile)) {
    throw "Chave SSH não encontrada: $KeyFile"
}

Write-Host "`n==> Túnel Postgres Chamelleon" -ForegroundColor Cyan
Write-Host "    Local:    localhost:$LocalPort" -ForegroundColor Gray
Write-Host "    Bancos:   chamelleon | diario-obra" -ForegroundColor Gray
Write-Host "    Usuário:  chamelleon" -ForegroundColor Gray
Write-Host "    Senha:    ssh ... ubuntu@$ServerIp `"sudo cat /var/log/chamelleon-bootstrap.log`"" -ForegroundColor Gray
Write-Host "`n    Mantenha esta janela aberta. Ctrl+C para encerrar.`n" -ForegroundColor Yellow

ssh -o StrictHostKeyChecking=accept-new -i $KeyFile -N -L "${LocalPort}:127.0.0.1:5432" "ubuntu@$ServerIp"
