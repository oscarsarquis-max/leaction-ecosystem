# Chamelleon

Monorepo da plataforma Chamelleon: backend Flask, frontend React e PostgreSQL.

## Estrutura

| Diretório   | Descrição                                      |
|-------------|------------------------------------------------|
| `backend/`  | API Python (Flask)                             |
| `frontend/` | Interface React (Vite)                         |
| `database/` | Scripts SQL e migrações                        |

## Pré-requisitos

- Python 3.11+
- Node.js 20+
- PostgreSQL 15+

## Início rápido

```powershell
# Na raiz do projeto Chamelleon
.\start-local.ps1
```

Ou manualmente:

```bash
# Backend (venv próprio do Chamelleon)
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py

# Frontend
cd frontend
npm install
npm run dev
```

Copie `.env.example` para `.env` e `backend/.env`, e ajuste `DATABASE_URL`.

O seed de demonstração (`/api/seed/*`) só existe com `CHAMELLEON_ENV=development` (ou `dev` / `local`) e `CHAMELLEON_ENABLE_DEV_SEED=1`. Sem `CHAMELLEON_ENV`, o ambiente é produção e essas rotas respondem 404. `SEED_DEV_ALLOW` não libera o seed. A resposta do seed não traz senha nem código; as credenciais ficam nas variáveis de desenvolvimento do ambiente local.

## Deploy

A publicação da aplicação é `scripts/deploy/02-deploy-app.ps1`. Ela envia o código e não substitui o `/opt/chamelleon/backend/.env` que já existe no servidor.

Produção usa o papel da EC2 `chamelleon-ec2` para SES e Bedrock. O `.env` de produção não leva `AWS_ACCESS_KEY_ID` nem `AWS_SECRET_ACCESS_KEY`. O desenvolvimento local usa o usuário `chamelleon-local-dev`. O usuário IAM do PanelDX não entra nessa credencial.

O e-mail de produção sai pelo SES. Duas variáveis nesse `.env` definem o envio:

| Variável | Papel |
|---|---|
| `AWS_SES_REGION` | Região do SES. Em produção é `us-east-2`: a conta está fora do sandbox e o domínio `paneldx.com.br` está verificado. Sem esta variável o código usa `AWS_REGION` da máquina, que nesta EC2 é `us-east-1` (sandbox, sem identidades). |
| `CHAMELLEON_EMAIL_FROM` | Remetente. O padrão do código é `noreply@chamelleon.com.br`. Enquanto o domínio não estiver verificado, o valor é `consultant@paneldx.com.br`. |

O log do envio registra a região, o remetente e o resultado (MessageId ou o erro). O código de acesso não entra nesse log.
