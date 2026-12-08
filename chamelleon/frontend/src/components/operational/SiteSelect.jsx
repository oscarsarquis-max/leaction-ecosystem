import { getIndustryLabels } from '../../utils/industryLabels';

export default function SiteSelect({
  sites = [],
  value,
  onChange,
  labels,
  allowAll = false,
  allowEmpty = true,
  emptyLabel,
  disabled = false,
  className = 'mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2',
}) {
  const placeholder = allowAll
    ? emptyLabel || `Todos os ${(labels?.unitPlural || 'unidades').toLowerCase()}`
    : emptyLabel || labels?.selectPrompt || 'Selecione a Unidade Operacional';

  return (
    <select
      className={className}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    >
      {allowEmpty && <option value="">{placeholder}</option>}
      {sites.map((site) => {
        const siteLabels = getIndustryLabels(site.industry_type);
        return (
          <option key={site.id} value={site.id}>
            {site.name} · {siteLabels.unit}
          </option>
        );
      })}
    </select>
  );
}
