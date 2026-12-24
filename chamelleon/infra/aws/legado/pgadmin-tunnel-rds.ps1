<#
.SYNOPSIS
  Túnel SSH ao RDS pelo bastion. Não é do Chamelleon.

.DESCRIPTION
  Acesso antigo ao RDS paneldx-database pelo bastion 3.145.51.253.
  O Chamelleon não usa este túnel. O Postgres do Chamelleon está na EC2
  e o túnel próprio é infra/aws/pgadmin-tunnel.ps1.

.EXAMPLE
  .\infra\aws\legado\pgadmin-tunnel-rds.ps1
#>
[CmdletBinding()]
param(
    [string]$BastionHost = 'ec2-user@3.145.51.253',
    [string]$KeyFile = 'C:\Projetos\Chaves\paneldx-bastion-key.pem',
    [int]$LocalPort = 5434,
    [string]$RdsHost = 'paneldx-database.czqyam2auctn.us-east-2.rds.amazonaws.com'
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $KeyFile)) {
    throw "Chave SSH não encontrada: $KeyFile"
}

Write-Host "`n==> Túnel RDS pelo bastion (não é do Chamelleon)" -ForegroundColor Yellow
Write-Host "    Local: localhost:$LocalPort -> ${RdsHost}:5432" -ForegroundColor Gray
Write-Host "`n    Mantenha esta janela aberta. Ctrl+C para encerrar.`n" -ForegroundColor Yellow

ssh -o StrictHostKeyChecking=accept-new -i $KeyFile -N -L "${LocalPort}:${RdsHost}:5432" $BastionHost
