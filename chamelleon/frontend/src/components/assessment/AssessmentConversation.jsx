import { useMemo, useState } from 'react';
import { sendAssessmentConversation } from '../../services/api';

function themeKey(item) {
  return `${item.dimension_key || ''}|${item.domain_key || ''}`;
}

function themeLabel(item) {
  const domain = item.domain_name || item.domain_key || 'domínio';
  const dimension = item.dimension_key || 'tema';
  return `${dimension} · ${domain}`;
}

export default function AssessmentConversation({ dimensions, answers, onApplied }) {
  const themes = useMemo(() => {
    const map = new Map();
    for (const dimension of dimensions || []) {
      for (const item of dimension.items || []) {
        const key = themeKey(item);
        if (!map.has(key)) {
          map.set(key, {
            key,
            label: themeLabel(item),
            dimension_key: item.dimension_key || '',
            domain_key: item.domain_key || '',
            items: [],
          });
        }
        map.get(key).items.push(item);
      }
    }
    return Array.from(map.values());
  }, [dimensions]);

  const [themeKeySelected, setThemeKeySelected] = useState('');
  const [history, setHistory] = useState([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  const selected = themes.find((theme) => theme.key === themeKeySelected) || themes[0];

  async function send(text) {
    if (!selected || sending) return;
    const message = (text ?? draft).trim();
    setSending(true);
    setError('');
    const previous = history;
    if (message) {
      setHistory([...history, { role: 'user', content: message }]);
      setDraft('');
    }
    try {
      const data = await sendAssessmentConversation({
        message,
        history: previous,
        dimension_key: selected.dimension_key,
        domain_key: selected.domain_key,
      });
      setHistory((current) => [...current, { role: 'assistant', content: data.reply || '' }]);
      if (data.updated_items?.length && onApplied) {
        onApplied(data.updated_items);
      }
    } catch (err) {
      setError(err.message || 'Não foi possível conversar agora.');
    } finally {
      setSending(false);
    }
  }

  if (!themes.length) return null;

  const total = selected?.items.length || 0;
  const answered = (selected?.items || []).filter((item) => answers?.[item.id] !== undefined).length;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wider text-chameleon">
        Conversa por tema
      </p>
      <h3 className="mt-1 text-lg font-semibold text-slate-800">Falar em vez de marcar o formulário</h3>
      <p className="mt-2 text-sm text-slate-500">
        A conversa cobre o tema aos poucos e grava a nota de cada pergunta que ficar clara.
        O que não entrar aqui continua no formulário, logo abaixo.
      </p>

      <label className="mt-4 block text-xs font-medium text-slate-500" htmlFor="assessment-theme">
        Tema
      </label>
      <select
        id="assessment-theme"
        className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
        value={selected?.key || ''}
        onChange={(event) => {
          setThemeKeySelected(event.target.value);
          setHistory([]);
        }}
      >
        {themes.map((theme) => (
          <option key={theme.key} value={theme.key}>
            {theme.label} ({theme.items.length} perguntas)
          </option>
        ))}
      </select>

      <p className="mt-3 text-sm text-slate-600">
        {`${answered} de ${total} perguntas deste tema respondidas.`}
      </p>

      <div className="mt-4 max-h-72 space-y-3 overflow-y-auto rounded-lg bg-slate-50 px-3 py-3">
        {history.length === 0 && (
          <p className="text-sm text-slate-500">A conversa deste tema ainda não começou.</p>
        )}
        {history.map((turn, index) => (
          <p
            key={`${turn.role}-${index}`}
            className={
              turn.role === 'user'
                ? 'ml-8 rounded-lg bg-chameleon/10 px-3 py-2 text-sm text-slate-800'
                : 'mr-8 rounded-lg bg-white px-3 py-2 text-sm text-slate-700 shadow-sm'
            }
          >
            {turn.content}
          </p>
        ))}
      </div>

      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}

      <div className="mt-4 flex gap-2">
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              send();
            }
          }}
          placeholder="Conte como este tema está hoje"
          className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm"
        />
        <button
          type="button"
          disabled={sending}
          onClick={() => send()}
          className="rounded-lg bg-chameleon px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        >
          {sending ? 'Enviando' : 'Enviar'}
        </button>
      </div>
    </section>
  );
}
