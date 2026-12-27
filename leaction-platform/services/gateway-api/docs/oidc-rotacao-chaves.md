# Rotação das chaves OIDC do Hub

As chaves RS256 **não entram no repositório**.

## Onde ficam

- JWKS (chave privada + pública): arquivo apontado por `OIDC_JWKS_PATH`, fora do clone. Em produção: `/var/www/leaction-platform/secrets/oidc-jwks.json`, modo `600`, dono `ubuntu`.
- Segredo dos cookies do provedor: `OIDC_COOKIE_KEYS_PATH` (`/var/www/leaction-platform/secrets/oidc-cookie-keys.txt`).
- `client_secret` do cliente `chamelleon`: variável `OIDC_CHAMELLEON_CLIENT_SECRET` no ambiente do gateway. No Chamelleon: `HUB_OIDC_CLIENT_SECRET`.
- Segredo dos eventos de acesso: `HUB_IDENTIDADE_SECRET` nos dois lados. Não usa `app_registry.webhook_secret`.

## Rotação da chave RS256

1. Gerar um JWKS novo com `node scripts/oidc-generate-jwks.js` para um arquivo temporário fora do git.
2. Publicar o JWKS com **as duas** chaves (a nova e a anterior) em `OIDC_JWKS_PATH`. O `kid` novo passa a assinar; o antigo continua só para conferência.
3. Recarregar o gateway (`pm2 reload gateway-api`).
4. Esperar mais de 10 minutos (validade do ID token).
5. Tirar a chave antiga do JWKS e recarregar de novo.

## Rotação do client_secret ou do segredo de identidade

Gerar o valor novo, gravar nos dois lados por stdin (sem tela, log ou commit) e conferir só os 8 primeiros caracteres do SHA-256. Recarregar gateway e Chamelleon.
