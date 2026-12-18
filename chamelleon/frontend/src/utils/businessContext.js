/**
 * Campos de contexto. As chaves gravadas são as mesmas em todo setor.
 * Rótulo, dica, exemplo e título vêm da configuração do setor.
 */

const FIELD_IDS = [
  { id: 'dados_clientes', legacyKey: 'dados_etnograficos', minChars: 40 },
  { id: 'dados_mercado', legacyKey: 'dados_mercado', minChars: 40 },
  { id: 'clima_organizacional', legacyKey: 'clima_organizacional', minChars: 40 },
];

const SECTOR_CONTEXT = {
  educacao: {
    key: 'educacao',
    title: 'Contexto da escola',
    place: 'escola',
    intro: 'Conte como a escola é de verdade. A DeXter usa isso para montar o roadmap na língua de vocês.',
    saved: 'Contexto da escola salvo.',
    incomplete: 'Preencha os três campos com pelo menos 40 caracteres cada (digite ou use Ditado).',
    fields: {
      dados_clientes: {
        label: 'Estudantes e famílias',
        hint: 'Perfil dos estudantes, etapas atendidas, famílias, expectativas e principais queixas.',
        placeholder:
          'Ex.: Ensino fundamental e médio, 620 estudantes; famílias pedem mais comunicação sobre a rotina e os resultados...',
      },
      dados_mercado: {
        label: 'Comunidade e concorrência',
        hint: 'Outras escolas da região, rede ou mantenedora, regulação e tendências.',
        placeholder:
          'Ex.: Três escolas no mesmo bairro; a mantenedora acompanha o resultado; famílias comparam a comunicação pelo aplicativo...',
      },
      clima_organizacional: {
        label: 'Ambiente da escola',
        hint: 'Equipe, coordenação, liderança, prontidão para mudança e para tecnologia.',
        placeholder:
          'Ex.: Coordenação alinhada; parte dos professores ainda resiste a registrar a aula no aplicativo; a direção apoia a mudança...',
      },
    },
  },
  construcao: {
    key: 'construcao',
    title: 'Contexto da obra',
    place: 'obra',
    intro: 'Conte como a obra é de verdade. A DeXter usa isso para montar o roadmap na língua do canteiro.',
    saved: 'Contexto da obra salvo.',
    incomplete: 'Preencha os três campos com pelo menos 40 caracteres cada (digite ou use Ditado).',
    fields: {
      dados_clientes: {
        label: 'Contratantes e usuários',
        hint: 'Quem contrata, tipo de obra, prazo, dores e o que o cliente cobra no canteiro.',
        placeholder:
          'Ex.: Obra residencial de médio porte para uma incorporadora; prazo apertado; o cliente cobra diário fotográfico e pouca surpresa de custo...',
      },
      dados_mercado: {
        label: 'Mercado e concorrência',
        hint: 'Outras construtoras, licitações, normas e pressão de prazo e custo.',
        placeholder:
          'Ex.: Concorrência forte em obra pública; fiscalização cobra a norma de segurança; falta mão de obra qualificada na região...',
      },
      clima_organizacional: {
        label: 'Ambiente da obra',
        hint: 'Equipe, mestre, engenharia, prontidão para mudança e para tecnologia.',
        placeholder:
          'Ex.: Mestre de obras experiente e resistente a aplicativo; a engenharia quer o diário no celular; a equipe ainda anota no papel...',
      },
    },
  },
  telecom: {
    key: 'telecom',
    title: 'Contexto empresarial',
    place: 'empresa',
    intro: 'Conte como a empresa é de verdade. A DeXter usa isso para montar o roadmap na língua do negócio.',
    saved: 'Contexto empresarial salvo.',
    incomplete: 'Preencha os três campos com pelo menos 40 caracteres cada (digite ou use Ditado).',
    fields: {
      dados_clientes: {
        label: 'Clientes',
        hint: 'Perfil dos clientes, segmentos atendidos, jornada, dores e expectativas.',
        placeholder:
          'Ex.: Base B2B em médias empresas de telecom; alta sensibilidade a SLA; decisores em TI e operações...',
      },
      dados_mercado: {
        label: 'Mercado e concorrência',
        hint: 'Concorrência, posicionamento, tendências setoriais e pressões externas.',
        placeholder:
          'Ex.: Mercado altamente regulado; concorrentes com ofertas digitais agressivas; demanda por fibra em expansão...',
      },
      clima_organizacional: {
        label: 'Ambiente organizacional',
        hint: 'Cultura, liderança, prontidão para mudança e expectativas sobre transformação e IA.',
        placeholder:
          'Ex.: Cultura enxuta com resistência em áreas legadas; liderança aberta à inovação; equipes precisam de capacitação...',
      },
    },
  },
};

const SECTOR_MATCHES = [
  { key: 'educacao', tokens: ['educacao', 'education', 'ensino', 'educacao-v1'] },
  { key: 'construcao', tokens: ['construcao', 'construcao-civil', 'construction', 'canteiro'] },
  { key: 'telecom', tokens: ['telecom', 'telecomunicac'] },
];

function fold(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

export function sectorContext(sector, frameworkId) {
  const raw = fold(`${frameworkId || ''} ${sector || ''}`);
  const found = SECTOR_MATCHES.find((item) => item.tokens.some((token) => raw.includes(token)));
  return SECTOR_CONTEXT[found?.key || 'telecom'];
}

export function contextFieldsFor(sector, frameworkId) {
  const copy = sectorContext(sector, frameworkId);
  return FIELD_IDS.map((field) => ({ ...field, ...copy.fields[field.id] }));
}

export const CONTEXT_FIELDS = contextFieldsFor(null, null);

export function readContextFromJourney(contextData = {}) {
  const values = {};
  FIELD_IDS.forEach((field) => {
    values[field.id] = contextData[field.id] || contextData[field.legacyKey] || '';
  });
  return values;
}

export function buildContextPayload(values) {
  const payload = {};
  FIELD_IDS.forEach((field) => {
    const trimmed = (values[field.id] || '').trim();
    payload[field.id] = trimmed;
    if (field.legacyKey !== field.id) {
      payload[field.legacyKey] = trimmed;
    }
  });
  return payload;
}

export function contextIsComplete(values) {
  return FIELD_IDS.every((field) => (values[field.id] || '').trim().length >= field.minChars);
}
