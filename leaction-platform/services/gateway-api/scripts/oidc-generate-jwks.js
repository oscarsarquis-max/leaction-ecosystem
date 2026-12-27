'use strict';

/**
 * Gera JWKS RS256 e chaves de cookie fora do repositório.
 * Uso: node scripts/oidc-generate-jwks.js <jwksPath> <cookieKeysPath>
 * Não imprime o material secreto.
 */

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

async function main() {
  const jwksPath = process.argv[2];
  const cookiePath = process.argv[3];
  if (!jwksPath || !cookiePath) {
    console.error('uso: node scripts/oidc-generate-jwks.js <jwksPath> <cookieKeysPath>');
    process.exit(1);
  }
  const { generateKeyPair, exportJWK } = await import('jose');
  const { privateKey } = await generateKeyPair('RS256', { extractable: true });
  const jwk = await exportJWK(privateKey);
  jwk.kid = crypto.randomBytes(8).toString('hex');
  jwk.use = 'sig';
  jwk.alg = 'RS256';
  fs.mkdirSync(path.dirname(jwksPath), { recursive: true });
  fs.writeFileSync(jwksPath, JSON.stringify({ keys: [jwk] }), { mode: 0o600 });
  const cookie = crypto.randomBytes(32).toString('hex');
  fs.writeFileSync(cookiePath, `${cookie}\n`, { mode: 0o600 });
  const prefix = crypto.createHash('sha256').update(fs.readFileSync(jwksPath)).digest('hex').slice(0, 8);
  console.log(`jwks_sha256_prefix=${prefix}`);
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
