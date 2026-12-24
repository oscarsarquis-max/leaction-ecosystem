import { useCallback, useEffect, useMemo, useState } from 'react';
import TdSprintSquadSection from '../components/td/TdSprintSquadSection';
import { getTransformationTeam, resendTeamInvite } from '../services/api';
import { createProfessional, updateProfessional } from '../services/tdApi';

const card = 'rounded-[18px] border border-[#e2e7e1] bg-white';
const STATUS_STYLE = {
  Sobrecarregada: 'bg-red-100 text-red-800',
  Alocada: 'bg-green-100 text-green-800',
  Livre: 'bg-blue-100 text-blue-800',
};
const ORIGIN_STYLE = {
  Roadmap: 'bg-blue-100 text-blue-800',
  Gemba: 'bg-amber-100 text-amber-800',
  DeXter: 'bg-violet-100 text-violet-800',
};

function statusLabel(person) {
  if (!person.challenge_count) return person.status;
  return `${person.status} · ${person.challenge_count}`;
}

export default function TransformationTeam() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [tab, setTab] = useState('Todos');
  const [selectedId, setSelectedId] = useState('');
  const [adding, setAdding] = useState(false);
  const [saving, setSaving] = useState(false);
  const [inviteNote, setInviteNote] = useState('');
  const [form, setForm] = useState({
    name: '',
    email: '',
    school_function: 'Professor',
    role: 'Dev',
    system_role: 'squad_member',
  });
  const [roleDraft, setRoleDraft] = useState('');
  const [functionDraft, setFunctionDraft] = useState('');
  const [sprintId, setSprintId] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const body = await getTransformationTeam();
      setData(body);
      setSelectedId((current) => current || body.people?.[0]?.id || '');
    } catch (err) {
      setError(err.message || 'Não foi possível abrir o time.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const people = data?.people || [];
  const tabs = useMemo(() => {
    const labels = ['Todos', ...new Set(people.map((person) => (
      person.role_label.startsWith('Especialista') ? 'Especialista' : person.role_label
    )))];
    return labels.map((label) => ({
      label,
      count: label === 'Todos'
        ? people.length
        : people.filter((person) => (
          label === 'Especialista' ? person.role_label.startsWith('Especialista') : person.role_label === label
        )).length,
    }));
  }, [people]);

  const visible = people.filter((person) => {
    const tabOk = tab === 'Todos'
      || (tab === 'Especialista' ? person.role_label.startsWith('Especialista') : person.role_label === tab);
    const text = `${person.name} ${person.email || ''}`.toLowerCase();
    return tabOk && text.includes(query.trim().toLowerCase());
  });
  const selected = people.find((person) => person.id === selectedId) || visible[0] || null;
  const atLimit = Boolean(data?.licenses?.at_limit);

  useEffect(() => {
    if (!selected) return;
    setRoleDraft(selected.role);
    setFunctionDraft(selected.school_function || '');
    setSprintId('');
  }, [selected?.id]);

  async function addPerson(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await createProfessional(form);
      setAdding(false);
      setForm({ name: '', email: '', school_function: 'Professor', role: 'Dev', system_role: 'squad_member' });
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível adicionar ao time.');
    } finally {
      setSaving(false);
    }
  }

  async function saveRole() {
    if (!selected) return;
    setSaving(true);
    setError('');
    try {
      await updateProfessional(selected.id, { role: roleDraft, school_function: functionDraft || null });
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível mudar o papel.');
    } finally {
      setSaving(false);
    }
  }

  if (!data) {
    return <p className="p-6 text-sm text-slate-500">{error || 'Carregando o time…'}</p>;
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Roadmap</p>
          <h1 className="font-display text-2xl font-semibold tracking-tight">Time da transformação</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">
            Quem conduz as iniciativas da escola. Não é o quadro de funcionários.
          </p>
        </div>
        <div className="text-sm">
          <p className="font-semibold text-slate-700">{data.licenses?.label}</p>
          <button
            type="button"
            disabled={atLimit}
            title={atLimit ? `O plano tem ${data.licenses.limit} licenças. Todas estão em uso.` : undefined}
            onClick={() => setAdding(true)}
            className="mt-2 min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            Adicionar ao time
          </button>
          {atLimit ? (
            <p className="mt-1 max-w-xs text-xs text-slate-500">O plano tem {data.licenses.limit} licenças. Todas estão em uso.</p>
          ) : null}
        </div>
      </header>
      {error ? <p className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {(data.indicators || []).map((item) => (
          <article key={item.label} className={`${card} p-3`}>
            <p className="text-xs text-slate-500">{item.label}</p>
            <p className="font-display text-2xl font-semibold">{item.value}</p>
            <p className="text-xs text-slate-500">{item.hint}</p>
          </article>
        ))}
      </section>

      <div className="flex flex-col gap-4 lg:flex-row">
        <section className={`${card} min-w-0 flex-1 p-4`}>
          <input
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            placeholder="Buscar por nome"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
            {tabs.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => setTab(item.label)}
                className={`min-h-11 shrink-0 rounded-full px-3 text-sm font-semibold ${tab === item.label ? 'bg-[#15803d] text-white' : 'bg-slate-100 text-slate-700'}`}
              >
                {item.label} · {item.count}
              </button>
            ))}
          </div>
          <ul className="mt-3 divide-y divide-slate-100">
            {visible.length === 0 ? <li className="py-3 text-sm text-slate-500">Ninguém neste filtro.</li> : null}
            {visible.map((person) => (
              <li key={person.id}>
                <button type="button" onClick={() => setSelectedId(person.id)} className={`flex w-full flex-col gap-1 px-2 py-3 text-left sm:flex-row sm:items-center sm:justify-between ${selected?.id === person.id ? 'bg-[#f6faf7]' : ''}`}>
                  <span>
                    <span className="block font-semibold">{person.name}</span>
                    <span className="block text-xs text-slate-500">{person.email}</span>
                  </span>
                  <span className="text-sm text-slate-700">{person.school_function_label}</span>
                  <span className="text-sm">{person.role_label}</span>
                  <span className={`w-fit rounded-full px-2 py-0.5 text-xs font-semibold ${STATUS_STYLE[person.status] || 'bg-slate-100'}`}>
                    {statusLabel(person)}
                  </span>
                  <span className="text-xs text-slate-500">No Chamelleon: {person.access}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        {selected ? (
          <aside className={`${card} w-full p-4 lg:w-96`}>
            <h2 className="text-lg font-semibold">{selected.name}</h2>
            <p className="text-sm text-slate-500">{selected.school_function_label} · {selected.role_label}</p>
            <p className={`mt-2 w-fit rounded-full px-2 py-0.5 text-xs font-semibold ${STATUS_STYLE[selected.status] || ''}`}>{selected.status}</p>
            {selected.challenge_count === 0 ? <p className="mt-3 text-sm font-medium text-blue-800">Livre para uma nova iniciativa</p> : null}
            <ul className="mt-3 space-y-2">
              {selected.challenges.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-2 text-sm">
                  <span>{item.title}</span>
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${ORIGIN_STYLE[item.origin] || 'bg-slate-100'}`}>{item.origin}</span>
                </li>
              ))}
            </ul>
            <p className="mt-4 text-sm text-slate-700"><span className="font-semibold">No Chamelleon. </span>{selected.access}: {selected.access_text}</p>
            {selected.can_resend_invite ? (
              <div className="mt-3">
                <button
                  type="button"
                  disabled={saving}
                  onClick={async () => {
                    setError('');
                    setInviteNote('');
                    setSaving(true);
                    try {
                      const result = await resendTeamInvite(selected.id);
                      setInviteNote(result.message || 'Convite reenviado. O link anterior deixou de valer.');
                    } catch (err) {
                      setError(err.message || 'Não foi possível reenviar o convite.');
                    } finally {
                      setSaving(false);
                    }
                  }}
                  className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold"
                >
                  Reenviar convite
                </button>
                {inviteNote ? <p className="mt-2 text-sm text-green-800">{inviteNote}</p> : null}
              </div>
            ) : null}
            <div className="mt-4 space-y-2">
              <p className="text-sm font-semibold">Alocar em iniciativa</p>
              <select className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" value={sprintId} onChange={(event) => setSprintId(event.target.value)}>
                <option value="">Escolha a iniciativa</option>
                {(data.open_sprints || []).map((sprint) => (
                  <option key={sprint.id} value={sprint.id}>{sprint.title}</option>
                ))}
              </select>
              {sprintId ? (
                <TdSprintSquadSection plain sprintId={sprintId} onSaved={() => void load()} onError={setError} />
              ) : null}
            </div>
            <div className="mt-4 space-y-2">
              <p className="text-sm font-semibold">Mudar papel</p>
              <label className="block text-xs text-slate-500">
                Função na escola
                <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900" value={functionDraft} onChange={(event) => setFunctionDraft(event.target.value)}>
                  <option value="">—</option>
                  {(data.school_functions || []).map((item) => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-slate-500">
                Papel no projeto
                <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900" value={roleDraft} onChange={(event) => setRoleDraft(event.target.value)}>
                  {(data.roles || []).map((item) => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </select>
              </label>
              <button type="button" onClick={saveRole} disabled={saving} className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold">
                Salvar papel
              </button>
            </div>
          </aside>
        ) : null}
      </div>

      <section className={`${card} p-4`}>
        <ul className="space-y-2 text-sm">
          {(data.notes || []).map((note) => (
            <li key={note.title}><span className="font-semibold">{note.title}. </span>{note.text}</li>
          ))}
        </ul>
      </section>

      {adding ? (
        <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/40 p-4 sm:items-center">
          <form onSubmit={addPerson} className={`${card} w-full max-w-lg space-y-3 p-5`}>
            <h2 className="text-lg font-semibold">Adicionar ao time</h2>
            <p className="text-xs text-slate-500">{data.licenses?.label}</p>
            <label className="block text-sm">Nome
              <input required className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
            </label>
            <label className="block text-sm">E-mail
              <input required type="email" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
            </label>
            <label className="block text-sm">Função na escola
              <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.school_function} onChange={(event) => setForm({ ...form, school_function: event.target.value })}>
                {(data.school_functions || []).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label className="block text-sm">Papel no projeto
              <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value })}>
                {(data.roles || []).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label className="block text-sm">No Chamelleon
              <select className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" value={form.system_role} onChange={(event) => setForm({ ...form, system_role: event.target.value })}>
                <option value="led">Gestora</option>
                <option value="squad_member">Colaborador</option>
              </select>
            </label>
            <div className="flex gap-2">
              <button type="submit" disabled={saving} className="min-h-11 rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white">Salvar</button>
              <button type="button" onClick={() => setAdding(false)} className="min-h-11 rounded-xl border border-slate-300 px-4 text-sm font-semibold">Cancelar</button>
            </div>
          </form>
        </div>
      ) : null}
    </div>
  );
}
