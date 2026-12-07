import { ANDON_BADGES } from '../constants/kaizen';

/** Origem real do ticket. Sem essa marca, o texto fica no termo guarda-chuva Gemba. */
export function isFieldDiarySource(sourceApp) {
  const source = String(sourceApp || '').trim().toLowerCase();
  return source === 'diario_obra' || source.includes('diario');
}

/** Extrai local e sintoma a partir da descrição gerada pelo Andon. */
export function parseOccurrenceFromTicket(ticket) {
  const description = (ticket?.description || '').trim();
  const title = (ticket?.title || '').trim();

  let location = '';
  let whatHappened = description || title;
  let immediateAction = '';

  if (description.includes('Local:')) {
    const parts = description.split('|').map((part) => part.trim());
    for (const part of parts) {
      if (part.startsWith('Local:')) {
        location = part.replace(/^Local:\s*/i, '').trim();
      } else if (part.startsWith('Ação na hora:')) {
        immediateAction = part.replace(/^Ação na hora:\s*/i, '').trim();
      } else if (!part.startsWith('EPI/Segurança:')) {
        whatHappened = part;
      }
    }
  }

  if (!location && /local:/i.test(description)) {
    const match = description.match(/Local:\s*([^|]+)/i);
    location = match?.[1]?.trim() || '';
  }

  const fromFieldDiary = isFieldDiarySource(ticket?.source_app);

  return {
    title,
    location: location || (fromFieldDiary ? 'Local não informado no RDO' : 'Local não informado'),
    whatHappened:
      whatHappened ||
      (fromFieldDiary
        ? 'Ocorrência registrada no Diário de Obra'
        : 'Ocorrência registrada no Gemba'),
    immediateAction,
    originLabel: fromFieldDiary ? 'Ocorrência original (RDO)' : 'Ocorrência original (Gemba)',
  };
}

export function getAndonBadges(ticket) {
  return ANDON_BADGES.filter((badge) => badge.match(ticket));
}

export function emptyKanbanBoard() {
  return {
    Alerta: [],
    Contencao: [],
    Cinco_Porques: [],
    Padronizacao: [],
    Concluido: [],
  };
}
