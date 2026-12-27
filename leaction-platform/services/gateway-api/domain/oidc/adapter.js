'use strict';

/**
 * Adapter Postgres do oidc-provider. Nada fica em memória.
 */

function expiresAt(expiresIn) {
  if (!expiresIn) return null;
  return new Date(Date.now() + Number(expiresIn) * 1000);
}

class PostgresOidcAdapter {
  constructor(name, pool) {
    this.name = name;
    this.pool = pool;
  }

  async upsert(id, payload, expiresIn) {
    const grantId = payload.grantId || null;
    const userCode = payload.userCode || null;
    const uid = payload.uid || null;
    await this.pool.query(
      `INSERT INTO oidc_payloads (type, id, payload, grant_id, user_code, uid, expires_at, consumed_at)
       VALUES ($1, $2, $3::jsonb, $4, $5, $6, $7, NULL)
       ON CONFLICT (type, id) DO UPDATE SET
         payload = EXCLUDED.payload,
         grant_id = EXCLUDED.grant_id,
         user_code = EXCLUDED.user_code,
         uid = EXCLUDED.uid,
         expires_at = EXCLUDED.expires_at`,
      [this.name, id, JSON.stringify(payload), grantId, userCode, uid, expiresAt(expiresIn)]
    );
  }

  async find(id) {
    const row = await this.#row(id);
    if (!row) return undefined;
    const payload = row.payload;
    if (row.consumed_at) payload.consumed = Math.floor(new Date(row.consumed_at).getTime() / 1000);
    return payload;
  }

  async findByUserCode(userCode) {
    const res = await this.pool.query(
      `SELECT payload, consumed_at, expires_at
         FROM oidc_payloads
        WHERE type = $1 AND user_code = $2
        LIMIT 1`,
      [this.name, userCode]
    );
    return this.#alive(res.rows[0]);
  }

  async findByUid(uid) {
    const res = await this.pool.query(
      `SELECT payload, consumed_at, expires_at
         FROM oidc_payloads
        WHERE type = $1 AND uid = $2
        LIMIT 1`,
      [this.name, uid]
    );
    return this.#alive(res.rows[0]);
  }

  async consume(id) {
    const res = await this.pool.query(
      `UPDATE oidc_payloads
          SET consumed_at = NOW()
        WHERE type = $1 AND id = $2 AND consumed_at IS NULL
        RETURNING id`,
      [this.name, id]
    );
    if (!res.rows.length) {
      throw new Error('oidc consume: already consumed or missing');
    }
  }

  async destroy(id) {
    await this.pool.query(`DELETE FROM oidc_payloads WHERE type = $1 AND id = $2`, [this.name, id]);
  }

  async revokeByGrantId(grantId) {
    await this.pool.query(`DELETE FROM oidc_payloads WHERE grant_id = $1`, [grantId]);
  }

  async #row(id) {
    const res = await this.pool.query(
      `SELECT payload, consumed_at, expires_at
         FROM oidc_payloads
        WHERE type = $1 AND id = $2
        LIMIT 1`,
      [this.name, id]
    );
    const row = res.rows[0];
    if (!row) return null;
    if (row.expires_at && new Date(row.expires_at).getTime() <= Date.now()) {
      await this.destroy(id);
      return null;
    }
    return row;
  }

  #alive(row) {
    if (!row) return undefined;
    if (row.expires_at && new Date(row.expires_at).getTime() <= Date.now()) return undefined;
    const payload = row.payload;
    if (row.consumed_at) payload.consumed = Math.floor(new Date(row.consumed_at).getTime() / 1000);
    return payload;
  }
}

module.exports = { PostgresOidcAdapter };
