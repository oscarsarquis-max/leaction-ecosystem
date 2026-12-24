/** Tira sigla e prefixo de domínio do que o gestor lê. */

const SMALL = new Set(['e', 'de', 'da', 'do', 'das', 'dos', 'em', 'para', 'com', 'a', 'o', 'as', 'os']);

export function plainLabel(text) {
  const raw = String(text || '')
    .replace(/\s*\([A-Za-z0-9]{1,8}\)\s*/g, ' ')
    .replace(/^[a-z]{1,4}\s*[·•]\s*/i, '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!raw) return '';
  const letters = raw.replace(/[^A-Za-zÀ-ÿ]/g, '');
  if (!letters || letters !== letters.toUpperCase() || letters.length < 4) return raw;
  return raw
    .toLowerCase()
    .split(' ')
    .map((word, index) => (index && SMALL.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1)))
    .join(' ');
}

export function readableLabel(text) {
  const clean = plainLabel(text);
  if (!clean || /^[a-z0-9]{1,4}$/i.test(clean)) return '';
  return clean;
}

export function plainPair(dimension, domain) {
  const left = plainLabel(dimension);
  const right = plainLabel(domain);
  if (left && right) return `${left} · ${right}`;
  return left || right;
}

export const GENESIS_PHASES = [
  { title: 'Lendo o diagnóstico', detail: 'As respostas e as falas já registradas.' },
  { title: 'Cruzando urgência e prática atual', detail: 'O que precisa de ação e o que já sustenta.' },
  { title: 'Escrevendo as iniciativas', detail: 'Título pelo valor, pergunta e métrica.' },
  { title: 'Organizando o quadro', detail: 'As 5 primeiras entram no quadro.' },
];

export function genesisPhaseIndex(faseAtual, statusIa) {
  if (String(statusIa || '').toUpperCase() === 'CONCLUIDO') return 4;
  const text = String(faseAtual || '').toLowerCase();
  if (text.includes('organiz')) return 3;
  if (text.includes('montando') || text.includes('escrev')) return 2;
  if (text.includes('cruzando')) return 1;
  return 0;
}

export function formatDecimal(value, digits) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '';
  const places = digits ?? (Number.isInteger(number) ? 1 : Math.min(2, String(value).split('.')[1]?.length || 1));
  return number.toLocaleString('pt-BR', {
    minimumFractionDigits: places,
    maximumFractionDigits: places,
  });
}

export function formatMeasure(value, unit) {
  const formatted = formatDecimal(value);
  const suffix = String(unit || '').trim();
  return suffix ? `${formatted} ${suffix}` : formatted;
}

export function formatPath(current, target, pct) {
  const progress = Number.isFinite(Number(pct)) ? Math.round(Number(pct)) : 0;
  return `${formatDecimal(current, 2)} de ${formatDecimal(target, 1)} (${progress}% do caminho)`;
}

export function genesisPhaseSentence(faseAtual, statusIa) {
  const index = genesisPhaseIndex(faseAtual, statusIa);
  if (index >= GENESIS_PHASES.length) return 'Trajetória organizada.';
  return `${GENESIS_PHASES[index].title}…`;
}

function practicePhrase(score) {
  const value = Number(score);
  if (!Number.isFinite(value)) return 'prática ainda não medida';
  if (value < 2) return 'prática inicial';
  if (value < 3) return 'prática parcial';
  return 'prática já consistente';
}

function levelPhrase(score, word) {
  const value = Number(score);
  if (!Number.isFinite(value)) return `${word} ainda não medida`;
  if (value >= 4) return `${word} alta`;
  if (value >= 3) return `${word} média`;
  return `${word} baixa`;
}

export function findingsFromSnapshot(snapshot) {
  const data = snapshot || {};
  const findings = [];
  const candidates = Array.isArray(data.block_candidates) ? data.block_candidates : [];
  const urgent = candidates.find((row) => row.quadrante === 'agir_agora') || candidates[0];
  if (urgent) {
    const name = plainPair(urgent.dimension_name, urgent.domain_name) || 'um tema do diagnóstico';
    const scale = data.escala_futuro === 'urgencia' ? 'urgência' : 'ambição';
    findings.push({
      text: `Tema mais urgente: ${name} (${levelPhrase(urgent.score_futuro ?? urgent.urgencia, scale)}, ${practicePhrase(urgent.score_presente ?? urgent.presente)}).`,
      tone: 'urgent',
    });
  }
  const sustain = Array.isArray(data.pontos_a_sustentar) ? data.pontos_a_sustentar : [];
  if (sustain.length) {
    const sample = plainPair(null, sustain[0]?.domain_name);
    findings.push({
      text: `${sustain.length} pontos a sustentar: a prática já cobre a urgência.${sample ? ` Entre eles, ${sample}.` : ''}`,
      tone: 'ok',
    });
  }
  const gemba = data.gemba && typeof data.gemba === 'object' ? data.gemba : {};
  const note = String(data.gemba_nota || gemba.resumo || '').trim();
  if (note) {
    const text = /^(sem |gemba)/i.test(note) ? note : `Gemba: ${note}.`;
    findings.push({ text, tone: 'watch' });
  }
  return findings;
}
