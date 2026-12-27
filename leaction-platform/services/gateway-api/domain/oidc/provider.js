'use strict';

const { PostgresOidcAdapter } = require('./adapter');
const {
  loadJwks,
  cookieKeys,
  clientSecret,
  issuer,
  cookiePath,
  chamelleonRedirect,
  chamelleonLogout,
  chamelleonBackchannel,
  oidcConfigured,
} = require('./segredos');

let providerPromise = null;

async function loadProviderModule() {
  return import('oidc-provider');
}

function buildClients() {
  const secret = clientSecret();
  if (!secret) return [];
  return [
    {
      client_id: 'chamelleon',
      client_secret: secret,
      redirect_uris: [chamelleonRedirect()],
      post_logout_redirect_uris: [chamelleonLogout()],
      grant_types: ['authorization_code'],
      response_types: ['code'],
      token_endpoint_auth_method: 'client_secret_basic',
      backchannel_logout_uri: chamelleonBackchannel(),
      backchannel_logout_session_required: true,
    },
  ];
}

async function findAccountFactory(pool) {
  return async function findAccount(_ctx, id) {
    const user = await pool.query(
      `SELECT id, email, full_name FROM users WHERE id = $1 LIMIT 1`,
      [id]
    );
    if (!user.rows.length) return undefined;
    const acesso = await pool.query(
      `SELECT papel, escopos, status, acesso_versao
         FROM identidade_acessos
        WHERE usuario_id = $1 AND sistema = 'chamelleon'
        LIMIT 1`,
      [id]
    );
    const row = acesso.rows[0];
    if (!row || row.status !== 'ativo') return undefined;
    const conta = user.rows[0];
    return {
      accountId: String(conta.id),
      async claims() {
        return {
          sub: String(conta.id),
          email: conta.email,
          email_verified: true,
          papel: row.papel,
          escopos: row.escopos || [],
          acesso_versao: Number(row.acesso_versao || 0),
        };
      },
    };
  };
}

async function createProvider(pool) {
  if (!oidcConfigured()) return null;
  const oidc = await loadProviderModule();
  const Provider = oidc.Provider || oidc.default;
  const jwks = loadJwks();
  const keys = cookieKeys();
  const path = cookiePath();

  const provider = new Provider(issuer(), {
    adapter: class extends PostgresOidcAdapter {
      constructor(name) {
        super(name, pool);
      }
    },
    clients: buildClients(),
    jwks,
    cookies: {
      keys,
      long: { path, sameSite: 'lax', secure: issuer().startsWith('https') },
      short: { path, sameSite: 'lax', secure: issuer().startsWith('https') },
    },
    pkce: { required: () => true },
    conformIdTokenClaims: false,
    scopes: ['openid', 'email', 'chamelleon'],
    claims: {
      openid: ['sub', 'amr'],
      email: ['email', 'email_verified'],
      chamelleon: ['papel', 'escopos', 'acesso_versao'],
    },
    features: {
      devInteractions: { enabled: false },
      rpInitiatedLogout: { enabled: true },
      backchannelLogout: { enabled: true },
      revocation: { enabled: true },
    },
    ttl: {
      Session: 12 * 60 * 60,
      IdToken: 10 * 60,
      Interaction: 60 * 60,
      Grant: 12 * 60 * 60,
      AccessToken: 10 * 60,
    },
    findAccount: await findAccountFactory(pool),
    async loadExistingGrant(ctx) {
      const grantId =
        ctx.oidc.result?.consent?.grantId ||
        (ctx.oidc.session && ctx.oidc.client
          ? ctx.oidc.session.grantIdFor(ctx.oidc.client.clientId)
          : undefined);
      if (grantId) {
        const existing = await ctx.oidc.provider.Grant.find(grantId);
        if (existing) return existing;
      }
      if (!ctx.oidc.session?.accountId || !ctx.oidc.client) return undefined;
      const grant = new ctx.oidc.provider.Grant({
        accountId: ctx.oidc.session.accountId,
        clientId: ctx.oidc.client.clientId,
      });
      grant.addOIDCScope('openid email chamelleon');
      grant.addOIDCClaims(['email', 'email_verified', 'papel', 'escopos', 'acesso_versao']);
      await grant.save();
      return grant;
    },
    interactions: {
      url(_ctx, interaction) {
        return `/entrar/${interaction.uid}`;
      },
    },
    clientBasedCORS() {
      return false;
    },
  });
  provider.proxy = true;
  return provider;
}

async function getProvider(pool) {
  if (!providerPromise) providerPromise = createProvider(pool);
  return providerPromise;
}

function resetProviderForTests() {
  providerPromise = null;
}

async function encerrarSessoesDaConta(pool, accountId) {
  await pool.query(
    `DELETE FROM oidc_payloads
      WHERE payload->>'accountId' = $1
         OR payload->'session'->>'accountId' = $1`,
    [String(accountId)]
  );
}

module.exports = { getProvider, resetProviderForTests, encerrarSessoesDaConta, createProvider };
