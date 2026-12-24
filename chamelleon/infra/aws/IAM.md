# IAM do Chamelleon

Produção não usa chave fixa. A EC2 `chamelleon-web-01` assume o papel `chamelleon-ec2`.

Desenvolvimento local usa o usuário `chamelleon-local-dev`.

Os dois recebem só a política `chamelleon-app-minimo`:

- `ses:SendEmail` e `ses:SendRawEmail` na identidade `chamelleon.com.br` em `us-east-2`, com remetente `*@chamelleon.com.br`
- `bedrock:InvokeModel` e `bedrock:InvokeModelWithResponseStream` no perfil `us.anthropic.claude-sonnet-4-6` e nos modelos de fundação `anthropic.claude-sonnet-4-6` em `us-east-1`, `us-east-2` e `us-west-2`

O usuário IAM `paneldx-user-admin` permanece para operar a conta. Ele não é a credencial da aplicação.

## Produção

- Papel: `chamelleon-ec2`
- Confiança: `ec2.amazonaws.com`
- Perfil de instância: `chamelleon-ec2`
- O `.env` de produção não contém `AWS_ACCESS_KEY_ID` nem `AWS_SECRET_ACCESS_KEY`
- O boto3 cai na cadeia padrão e lê o papel pelo IMDSv2

## Máquina nova

`scripts/deploy/01-provision-ec2.ps1` descreve a criação do papel, do perfil e a associação na instância nova. Não rode esse script só para reaplicar o papel na máquina que já está no ar.

## Local

Grave a chave de `chamelleon-local-dev` só no `.env` local. Não versione essa chave. O remetente local precisa ser `*@chamelleon.com.br`.
