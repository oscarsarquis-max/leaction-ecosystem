<#
.SYNOPSIS
  Dump somente leitura do RDS paneldx-database. A senha e pedida pelo proprio pg_dump.

.DESCRIPTION
  Nao usa PGPASSWORD e nao cria .pgpass.
  O endpoint publico do RDS nao aceita esta maquina: o acesso e pelo tunel do bastion.
  A porta local 5434 esta ocupada pelo Postgres Docker paneldx_db. Nao use 5434.
  Abra o tunel numa porta livre, por exemplo:

    ssh -i "C:\Projetos\Chaves\paneldx-bastion-key.pem" -N -L 15434:paneldx-database.czqyam2auctn.us-east-2.rds.amazonaws.com:5432 ec2-user@3.145.51.253

  O bastion so libera SSH para o IP ja autorizado no security group. O dump precisa
  acontecer antes de desligarem o bastion.

.EXAMPLE
  .\infra\aws\legado\dump-paneldx-rds.ps1
  .\infra\aws\legado\dump-paneldx-rds.ps1 -Port 15434 -User postgres -Database paneldx_db
#>
[CmdletBinding()]
param(
    [string]$HostName = '127.0.0.1',
    [int]$Port = 15434,
    [string]$User,
    [string]$Database = 'paneldx_db',
    [string]$PgDump = 'C:\Program Files\PostgreSQL\18\bin\pg_dump.exe',
    [string]$OutDir = 'C:\Projetos\backups\paneldx'
)

$ErrorActionPreference = 'Stop'

if ($Port -eq 5434) {
    throw "A porta 5434 nesta maquina e o Postgres local paneldx_db, nao o RDS. Abra o tunel em outra porta, por exemplo 15434."
}

if (-not (Test-Path $PgDump)) {
    throw "pg_dump nao encontrado: $PgDump"
}

$dumpVersion = & $PgDump --version
Write-Host "pg_dump: $dumpVersion"
Write-Host "Servidor esperado: PostgreSQL 17.9 em paneldx-database (us-east-2)."

if (-not $User) {
    $User = Read-Host 'Usuario do banco (nao e a senha)'
}
if (-not $User) {
    throw "Informe o usuario do banco."
}

$tcp = New-Object System.Net.Sockets.TcpClient
try {
    $iar = $tcp.BeginConnect($HostName, $Port, $null, $null)
    if (-not $iar.AsyncWaitHandle.WaitOne(5000, $false)) {
        throw "Porta ${HostName}:${Port} nao respondeu. Abra o tunel do bastion antes do dump."
    }
    $tcp.EndConnect($iar)
} finally {
    $tcp.Close()
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$outFile = Join-Path $OutDir "paneldx-rds-$stamp.dump"

# A senha fica so no prompt do pg_dump. Nao gravar PGPASSWORD nem .pgpass.
if (Test-Path Env:PGPASSWORD) {
    Remove-Item Env:PGPASSWORD
}

Write-Host "Dump de ${HostName}:${Port}/${Database} para $outFile"
Write-Host "O pg_dump vai pedir a senha. Ela nao e lida por este script."

& $PgDump `
    --host=$HostName `
    --port=$Port `
    --username=$User `
    --dbname=$Database `
    --format=custom `
    --no-owner `
    --no-privileges `
    --verbose `
    --file=$outFile `
    --password

if ($LASTEXITCODE -ne 0) {
    throw "pg_dump falhou com codigo $LASTEXITCODE"
}
if (-not (Test-Path $outFile)) {
    throw "Dump nao foi gravado: $outFile"
}

$item = Get-Item $outFile
$hash = (Get-FileHash -Algorithm SHA256 -Path $outFile).Hash.ToLower()
Write-Host "Arquivo: $outFile"
Write-Host "Tamanho: $($item.Length) bytes"
Write-Host "SHA256: $hash"
