# Legado — não é do Chamelleon

Esta pasta guarda o acesso antigo ao RDS e ao bastion que o Chamelleon usava antes de ter Postgres próprio na EC2.

Nada daqui é túnel, deploy ou credencial do Chamelleon. O Chamelleon usa `infra/aws/pgadmin-tunnel.ps1` e a chave `C:\Projetos\Chaves\chamelleon-deploy-ed25519`.

Os arquivos abaixo ficam só como registro. Não entram no deploy e não são chamados pela aplicação.

- `pgadmin-tunnel-rds.ps1` — túnel antigo ao RDS pelo bastion
- `dump-paneldx-rds.ps1` — dump somente leitura desse RDS
- `scripts/` — inspeções antigas que liam o banco legado. A aplicação lê o snapshot em `backend/app/data/legacy_snapshot/`.
