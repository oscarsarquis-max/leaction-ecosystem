function numero(value, digits = 2) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString('pt-BR', {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  });
}

export default function SectorReference({ sector }) {
  if (!sector) return null;
  if (sector.kind !== 'setor') {
    return (
      <div className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
        <p className="font-semibold">Escolas do setor</p>
        <p className="mt-1">{sector.label}</p>
        {sector.formation ? <p className="mt-1 text-slate-500">{sector.formation}</p> : null}
      </div>
    );
  }
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
      <p className="font-semibold">Escolas do setor ({sector.n})</p>
      <p className="mt-1">
        Faixa {numero(sector.p25)}–{numero(sector.p75)}. Mediana {numero(sector.published_median)}.
      </p>
      {sector.position ? <p className="mt-1">{sector.position}</p> : null}
    </div>
  );
}

export function referenciaDoKr(data, driver, kr) {
  const mapa = data?.sector_reference || {};
  const dimensao = driver?.dimension_key;
  const dominio = kr?.domain_key;
  if (dimensao && dominio && mapa[`${dimensao}|${dominio}`]) return mapa[`${dimensao}|${dominio}`];
  if (dimensao && mapa[`${dimensao}|`]) return mapa[`${dimensao}|`];
  return null;
}
