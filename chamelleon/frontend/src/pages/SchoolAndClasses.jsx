import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { disconnectSchool, getSchoolProfile, updateSchoolProfile } from '../services/api';
import { updateOperationalSite } from '../services/operationalApi';

const card = 'rounded-[18px] border border-[#e2e7e1] bg-white';

function fact(label, value, hint) {
  return (
    <div key={label}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-sm font-semibold text-slate-900">{value || '—'}</p>
      {hint ? <p className="text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

export default function SchoolAndClasses() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);
  const [eventsOpen, setEventsOpen] = useState(false);
  const [filter, setFilter] = useState('Todas');
  const [institutionId, setInstitutionId] = useState('');
  const [institutionName, setInstitutionName] = useState('');
  const [editingName, setEditingName] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try {
      const body = await getSchoolProfile();
      setData(body);
      const school = body.school || {};
      setForm({
        name: school.name || '',
        network: school.network || '',
        stages: school.stages || '',
        document: school.document || '',
        address: school.address || '',
        student_count: school.student_count ?? '',
        employee_count: school.employee_count ?? '',
      });
    } catch (err) {
      setError(err.message || 'Não foi possível abrir a escola.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const classes = useMemo(() => {
    const rows = data?.classes || [];
    if (filter === 'Todas') return rows;
    return rows.filter((row) => row.shift === filter || row.stage === filter);
  }, [data, filter]);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await updateSchoolProfile({
        ...form,
        student_count: form.student_count === '' ? null : Number(form.student_count),
        employee_count: form.employee_count === '' ? null : Number(form.employee_count),
      });
      setEditing(false);
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível salvar os dados da escola.');
    } finally {
      setSaving(false);
    }
  }

  async function connect(event) {
    event.preventDefault();
    const site = (data?.units || [])[0];
    if (!site) {
      setError('Cadastre uma unidade da escola antes de conectar.');
      return;
    }
    setError('');
    try {
      const typed = institutionName.trim();
      if (typed) {
        await updateSchoolProfile({ inove_institution_name: typed });
      }
      await updateOperationalSite(site.id, { inove_instituicao_id: institutionId.trim() });
      setInstitutionId('');
      setInstitutionName('');
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível conectar ao inove4us.');
    }
  }

  async function saveInstitutionName(event) {
    event.preventDefault();
    setError('');
    try {
      await updateSchoolProfile({ inove_institution_name: institutionName.trim() });
      setEditingName(false);
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível salvar o nome da instituição.');
    }
  }

  async function disconnect() {
    if (!window.confirm('Desconectar do inove4us? O histórico de turmas e aulas fica na escola.')) return;
    setError('');
    try {
      await disconnectSchool();
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível desconectar.');
    }
  }

  if (!data) {
    return <p className="p-6 text-sm text-slate-500">{error || 'Carregando a escola…'}</p>;
  }

  const school = data.school || {};
  const connection = data.connection || {};
  const filters = ['Todas', ...(data.filters?.shifts || []), ...(data.filters?.stages || [])];
  const round = [school.round ? `rodada ${school.round}` : null, school.round_label].filter(Boolean).join(' · ');

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-display text-2xl font-semibold tracking-tight text-slate-900">A escola e suas turmas</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">
            Quem é a escola, onde ela funciona e as turmas que o inove4us envia. Os dados da escola você edita aqui; as turmas vêm do inove4us e do School.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setEditing(true)} className="min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white">
            Editar dados da escola
          </button>
          <Link to="/meus-dados" className="inline-flex min-h-11 items-center rounded-xl border border-slate-300 px-4 text-sm font-semibold text-slate-800">
            Abrir contexto da escola
          </Link>
        </div>
      </header>
      {error ? <p className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}

      <section className={`${card} p-4 sm:p-5`}>
        <h2 className="text-lg font-semibold text-slate-900">{school.name}</h2>
        {school.network ? <p className="text-sm text-slate-500">{school.network}</p> : null}
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {fact('Documento', school.document, 'CNPJ da mantenedora')}
          {fact('Endereço', school.address)}
          {fact('Etapas', school.stages)}
          {fact('Alunos', school.student_count ?? '—', 'informado pela escola')}
          {fact(
            'Equipe',
            school.employee_count != null ? `${school.employee_count} pessoas` : `${school.team_count || 0} pessoas`,
            `${school.teacher_count || 0} professores`,
          )}
          {fact('Framework', school.framework_name, round || null)}
        </div>
      </section>

      <section className={`${card} p-4 sm:p-5`}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-semibold">Conexão com o inove4us</h2>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${connection.connected ? 'bg-green-100 text-green-800' : 'bg-slate-100 text-slate-600'}`}>
            {connection.connected ? 'Conectada' : 'Não conectada'}
          </span>
        </div>
        {connection.connected ? (
          <>
            <p className="mt-2 max-w-2xl text-sm text-slate-600">
              A escola recebe turmas, aulas planejadas e dadas, metodologia ativa e ocorrências. Nada sobre alunos ou o conteúdo da aula.
            </p>
            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Instituição no inove4us</dt>
                <dd className="font-semibold">{connection.institution_name}</dd>
                {connection.institution_id && connection.institution_name !== connection.institution_id ? (
                  <dd className="text-xs text-slate-500">{connection.institution_id}</dd>
                ) : null}
              </div>
              <div>
                <dt className="text-slate-500">Última atualização</dt>
                <dd className="font-semibold">
                  {connection.last_sync_at ? new Date(connection.last_sync_at).toLocaleString('pt-BR') : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Turmas recebidas</dt>
                <dd className="font-semibold">{connection.classes_received}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Aulas recebidas (30 dias)</dt>
                <dd className="font-semibold">{connection.lessons_received_30d}</dd>
              </div>
            </dl>
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" onClick={() => setEventsOpen((open) => !open)} className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold">
                Ver o que chegou
              </button>
              <button
                type="button"
                onClick={() => {
                  setInstitutionName(connection.institution_name === connection.institution_id ? '' : (connection.institution_name || ''));
                  setEditingName(true);
                }}
                className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold"
              >
                Editar nome
              </button>
              <button type="button" onClick={disconnect} className="min-h-11 rounded-xl border border-red-200 px-4 text-sm font-semibold text-red-700">
                Desconectar
              </button>
            </div>
            {editingName ? (
              <form onSubmit={saveInstitutionName} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
                <label className="block flex-1 text-sm">
                  <span className="font-medium text-slate-700">Nome da instituição</span>
                  <input
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                    value={institutionName}
                    onChange={(event) => setInstitutionName(event.target.value)}
                    placeholder="Como a escola aparece aqui"
                    required
                  />
                </label>
                <button type="submit" className="min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white">
                  Salvar nome
                </button>
              </form>
            ) : null}
            {eventsOpen ? (
              <ul className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-100 text-sm">
                {(data.events || []).length === 0 ? <li className="px-3 py-2 text-slate-500">Nenhum evento processado ou ignorado.</li> : null}
                {(data.events || []).map((item) => (
                  <li key={item.id} className="flex flex-wrap justify-between gap-2 px-3 py-2">
                    <span>{item.class_name || item.event_type}</span>
                    <span className="text-slate-500">{item.status}{item.received_at ? ` · ${new Date(item.received_at).toLocaleString('pt-BR')}` : ''}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        ) : (
          <form onSubmit={connect} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
            <label className="block text-sm">
              <span className="font-medium text-slate-700">Nome da instituição</span>
              <input
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 sm:w-64"
                value={institutionName}
                onChange={(event) => setInstitutionName(event.target.value)}
                placeholder="Como a escola aparece aqui"
              />
            </label>
            <label className="block text-sm">
              <span className="font-medium text-slate-700">Id no inove4us</span>
              <input
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 sm:w-72"
                value={institutionId}
                onChange={(event) => setInstitutionId(event.target.value)}
                placeholder="Id da instituição"
                required
              />
            </label>
            <button type="submit" className="min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white">
              Conectar
            </button>
          </form>
        )}
      </section>

      <section className={`${card} p-4 sm:p-5`}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Unidades da escola</h2>
          <span className="flex flex-wrap gap-3">
            <Link to="/operational/sites" className="min-h-11 inline-flex items-center text-sm font-semibold text-[#15803d]">
              Gerenciar unidades
            </Link>
            <Link to="/operational/sites" className="min-h-11 inline-flex items-center text-sm font-semibold text-[#15803d]">
              Nova unidade
            </Link>
          </span>
        </div>
        {data.organizational_units_hidden > 0 ? (
          <p className="mt-2 text-xs text-slate-500">
            Há {data.organizational_units_hidden} unidade(s) organizacional(is) guardada(s). Elas não aparecem nesta ficha.
          </p>
        ) : null}
        <ul className="mt-3 space-y-2">
          {(data.units || []).length === 0 ? <li className="text-sm text-slate-500">Nenhuma unidade operacional ainda.</li> : null}
          {(data.units || []).map((unit) => (
            <li key={unit.id} className="rounded-xl border border-slate-100 px-3 py-3 text-sm">
              <p className="font-semibold">{unit.name}</p>
              <p className="text-slate-600">
                {unit.classes} turmas · {unit.teachers} {unit.teachers === 1 ? 'professor' : 'professores'}
                {unit.shifts?.length ? ` · ${unit.shifts.join(', ')}` : ''}
              </p>
              <p className="text-xs text-slate-500">{unit.address || 'Sem endereço'} · {unit.connected ? 'inove4us conectado' : 'sem conexão'}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className={`${card} p-4 sm:p-5`}>
        <h2 className="text-lg font-semibold">Turmas</h2>
        <p className="mt-1 text-sm text-slate-600">Para criar ou renomear turma, use o School.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {filters.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setFilter(item)}
              className={`min-h-11 rounded-full px-3 text-sm font-semibold ${filter === item ? 'bg-[#15803d] text-white' : 'bg-slate-100 text-slate-700'}`}
            >
              {item}
            </button>
          ))}
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-[720px] w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="py-2 pr-3">Turma</th>
                <th className="py-2 pr-3">Turno</th>
                <th className="py-2 pr-3">Professora referência</th>
                <th className="py-2 pr-3">Aulas dadas</th>
                <th className="py-2 pr-3">Metod. ativa</th>
                <th className="py-2 pr-3">Ocorrências</th>
                <th className="py-2">Situação</th>
              </tr>
            </thead>
            <tbody>
              {classes.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-3 text-slate-500">Nenhuma turma neste filtro.</td>
                </tr>
              ) : null}
              {classes.map((row) => (
                <tr
                  key={row.id}
                  className="cursor-pointer border-t border-slate-100"
                  onClick={() => navigate(row.href)}
                >
                  <td className="py-3 pr-3 font-semibold">{row.name}</td>
                  <td className="py-3 pr-3">{row.shift || '—'}</td>
                  <td className="py-3 pr-3">{row.reference_teacher || '—'}</td>
                  <td className={`py-3 pr-3 ${row.lessons_given_pct != null && row.lessons_given_pct < 90 ? 'text-amber-700' : ''}`}>
                    {row.lessons_given_pct == null ? '—' : `${row.lessons_given_pct}%`}
                  </td>
                  <td className="py-3 pr-3">{row.active_method_pct == null ? '—' : `${row.active_method_pct}%`}</td>
                  <td className="py-3 pr-3">{row.occurrences}</td>
                  <td className="py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${row.status === 'Atenção' ? 'bg-red-100 text-red-800' : 'bg-green-100 text-green-800'}`}>
                      {row.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-slate-500">Aulas dadas e ocorrências dos últimos 30 dias. Clique numa turma para abrir a semana dela.</p>
      </section>

      {editing ? (
        <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/40 p-4 sm:items-center">
          <form onSubmit={save} className={`${card} max-h-[90vh] w-full max-w-lg space-y-3 overflow-y-auto p-5`}>
            <h2 className="text-lg font-semibold">Editar dados da escola</h2>
            {[
              ['name', 'Nome da escola'],
              ['network', 'Rede'],
              ['stages', 'Etapas'],
              ['document', 'Documento'],
              ['address', 'Endereço'],
            ].map(([key, label]) => (
              <label key={key} className="block text-sm">
                <span className="font-medium">{label}</span>
                <input className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form[key] || ''} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
              </label>
            ))}
            <label className="block text-sm">
              <span className="font-medium">Alunos (informado pela escola)</span>
              <input type="number" min="0" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.student_count} onChange={(event) => setForm({ ...form, student_count: event.target.value })} />
            </label>
            <label className="block text-sm">
              <span className="font-medium">Pessoas na equipe</span>
              <input type="number" min="0" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.employee_count} onChange={(event) => setForm({ ...form, employee_count: event.target.value })} />
            </label>
            <div className="flex gap-2">
              <button type="submit" disabled={saving} className="min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white">
                {saving ? 'Salvando…' : 'Salvar'}
              </button>
              <button type="button" onClick={() => setEditing(false)} className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold">
                Cancelar
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </div>
  );
}
