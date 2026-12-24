# pgAdmin — Postgres da EC2 do Chamelleon

O banco de produção do Chamelleon fica na EC2 `chamelleon.com.br`, não num RDS.

## Túnel SSH

```powershell
ssh -i "C:\Projetos\Chaves\chamelleon-deploy-ed25519" -N -L 5435:127.0.0.1:5432 ubuntu@18.227.125.118
```

Ou: `.\infra\aws\pgadmin-tunnel.ps1`

## Servidores registrados no pgAdmin

| Nome no pgAdmin | Host | Porta | Database | Usuário |
|-----------------|------|-------|----------|---------|
| Chamelleon PROD (AWS) | 127.0.0.1 | **5435** | chamelleon | chamelleon |
| Diario de Obra PROD (AWS) | 127.0.0.1 | **5435** | diario-obra | chamelleon |

- **Sem SSH tunnel no pgAdmin** — túnel manual no terminal.
- Senha dos dois bancos: a do usuário `chamelleon` na EC2 (bootstrap log).
- Re-registrar após reinstalar pgAdmin: `python infra/aws/register-pgadmin-servers.py`
