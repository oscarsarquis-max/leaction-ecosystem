function normalizeIndustry(industry) {
  return String(industry || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

/** Cor da faixa e do avatar a partir do industry de companies-overview. */
export function sectorStyle(industry) {
  const key = normalizeIndustry(industry);
  if (key.includes('telecom')) {
    return { color: '#0284c7', tint: '#e0f2fe', label: 'Telecomunicações' };
  }
  if (key.includes('constru') || key.includes('engenharia')) {
    return { color: '#d97706', tint: '#fef3c7', label: 'Construção Civil' };
  }
  if (key.includes('educa')) {
    return { color: '#7c3aed', tint: '#ede9fe', label: 'Educação' };
  }
  return { color: '#475569', tint: '#f1f5f9', label: industry || 'Sem setor' };
}

/** Duas iniciais. Remove o sufixo "(...)". Uma palavra usa as duas primeiras letras. */
export function companyInitials(name) {
  const cleaned = String(name || '')
    .replace(/\([^)]*\)/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (!cleaned) return '—';
  const words = cleaned.split(' ').filter(Boolean);
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return `${words[0][0] || ''}${words[1][0] || ''}`.toUpperCase();
}
