'use strict';

const PAPEIS = new Set(['administrador', 'gestor', 'executor', 'consultor']);
const DEMO_LOCAIS = new Set(['gestor', 'consultor', 'executor']);

function emailNorm(email) {
  return String(email || '')
    .trim()
    .toLowerCase();
}

function contaDemo(email) {
  const local = emailNorm(email).split('@')[0] || '';
  return DEMO_LOCAIS.has(local);
}

function validarEscopos(papel, escopos) {
  const lista = Array.isArray(escopos) ? escopos : [];
  if (!PAPEIS.has(papel)) return { ok: false, erro: 'papel_invalido' };
  if (papel === 'administrador') {
    if (lista.length) return { ok: false, erro: 'escopo_invalido' };
    return { ok: true, escopos: [] };
  }
  const tipos = lista.map((e) => String(e?.tipo || ''));
  const empresas = lista.filter((e) => e.tipo === 'empresa');
  if (papel === 'gestor') {
    const redes = lista.filter((e) => e.tipo === 'rede');
    const soEmpresa = empresas.length === 1 && lista.length === 1;
    const soRede = redes.length === 1 && lista.length === 1;
    if (!soEmpresa && !soRede) return { ok: false, erro: 'escopo_invalido' };
    return { ok: true, escopos: lista };
  }
  if (papel === 'executor') {
    if (empresas.length !== 1) return { ok: false, erro: 'escopo_invalido' };
    if (tipos.some((t) => t !== 'empresa' && t !== 'iniciativa')) {
      return { ok: false, erro: 'escopo_invalido' };
    }
    return { ok: true, escopos: lista };
  }
  if (papel === 'consultor') {
    const escritorios = lista.filter((e) => e.tipo === 'escritorio');
    if (escritorios.length !== 1) return { ok: false, erro: 'escopo_invalido' };
    if (!empresas.length) return { ok: false, erro: 'escopo_invalido' };
    if (tipos.some((t) => t !== 'escritorio' && t !== 'empresa')) {
      return { ok: false, erro: 'escopo_invalido' };
    }
    return { ok: true, escopos: lista };
  }
  return { ok: false, erro: 'papel_invalido' };
}

function idsEmpresas(escopos) {
  return (Array.isArray(escopos) ? escopos : [])
    .filter((e) => e && e.tipo === 'empresa')
    .map((e) => String(e.id));
}

function conferirEmpresas(escopos, catalogo) {
  const porId = new Map((catalogo || []).map((e) => [String(e.id), e]));
  const iniciativas = new Set();
  for (const emp of catalogo || []) {
    for (const ini of emp.iniciativas || []) iniciativas.add(String(ini.id));
  }
  for (const escopo of Array.isArray(escopos) ? escopos : []) {
    if (!escopo || !escopo.id) return { ok: false, erro: 'escopo_invalido' };
    if (escopo.tipo === 'empresa' || escopo.tipo === 'rede' || escopo.tipo === 'escritorio') {
      if (!porId.has(String(escopo.id))) return { ok: false, erro: 'escopo_invalido' };
    } else if (escopo.tipo === 'iniciativa') {
      if (!iniciativas.has(String(escopo.id))) return { ok: false, erro: 'escopo_invalido' };
    }
  }
  return { ok: true };
}

function conferirDemo(email, escopos, catalogo) {
  if (!contaDemo(email)) return { ok: true };
  const porId = new Map((catalogo || []).map((e) => [String(e.id), e]));
  for (const escopo of Array.isArray(escopos) ? escopos : []) {
    if (!escopo || escopo.tipo === 'iniciativa') continue;
    const emp = porId.get(String(escopo.id));
    if (!emp || emp.demo !== true) return { ok: false, erro: 'demo_obrigatorio' };
  }
  return { ok: true };
}

function enriquecerEscopos(escopos, catalogo) {
  const porId = new Map((catalogo || []).map((e) => [String(e.id), e]));
  return (Array.isArray(escopos) ? escopos : []).map((e) => {
    const hit = porId.get(String(e.id));
    return {
      tipo: e.tipo,
      id: String(e.id),
      nome: e.nome || hit?.nome || String(e.id),
    };
  });
}

module.exports = {
  PAPEIS,
  emailNorm,
  contaDemo,
  validarEscopos,
  conferirEmpresas,
  conferirDemo,
  enriquecerEscopos,
  idsEmpresas,
};
