import { useEffect, useMemo, useState } from 'react';
import DictationMicButton from '../DictationMicButton';
import { useVoiceDictation } from '../../hooks/useVoiceDictation';
import { sendAssessmentConversation } from '../../services/api';
import { microphoneDeniedText, watchMicrophonePermission } from '../../utils/speechDevice';

const DRAFT_FIELD = 'assessment-conversation';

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
  const [micDenied, setMicDenied] = useState(false);
  const {
    status,
    isListening,
    activeFieldId,
    fieldHighlight,
    speechSupported,
    speechEnv,
    helpText,
    toggleDictation,
    stopDictation,
  } = useVoiceDictation({
    onValueChange: (_fieldId, value) => setDraft(value),
    disabled: sending,
  });
  const listening = isListening && activeFieldId === DRAFT_FIELD;
  const canSpeak = speechSupported && !micDenied;

  useEffect(() => watchMicrophonePermission(setMicDenied), []);

  useEffect(() => {
    if (/permita o microfone|permita microfone/i.test(status)) setMicDenied(true);
  }, [status]);

  const selected = themes.find((theme) => theme.key === themeKeySelected) || themes[0];

  async function send(text) {
    if (!selected || sending) return;
    if (listening) stopDictation();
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
      <h3 className="mt-1 text-lg font-semibold text-slate-800">
        {canSpeak ? 'Falar em vez de marcar o formulário' : 'Conversar em vez de marcar o formulário'}
      </h3>
      <p className="mt-2 text-sm text-slate-500">
        {canSpeak ? 'Fale ou escreva.' : 'Escreva.'}
        {' '}
        A conversa cobre o tema aos poucos e grava a nota de cada pergunta que ficar clara.
        O que não entrar aqui continua no formulário, logo abaixo.
      </p>
      {canSpeak ? (
        <p className="mt-2 text-sm text-slate-500">{helpText}</p>
      ) : (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {micDenied ? microphoneDeniedText(speechEnv) : helpText}
        </p>
      )}

      <label className="mt-4 block text-xs font-medium text-slate-500" htmlFor="assessment-theme">
        Tema
      </label>
      <select
        id="assessment-theme"
        className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
        value={selected?.key || ''}
        onChange={(event) => {
          if (listening) stopDictation();
          setThemeKeySelected(event.target.value);
          setHistory([]);
          setDraft('');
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

      {listening && (
        <p
          className="mt-4 rounded-xl border border-red-200 bg-gradient-to-r from-red-50 to-violet-50 px-3 py-2 text-sm font-semibold text-[#4A2E80]"
          role="status"
          aria-live="polite"
        >
          Ouvindo. {status || 'Fale e corrija o texto antes de enviar.'}
        </p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <input
          id="assessment-conversation-draft"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              send();
            }
          }}
          placeholder="Conte como este tema está hoje"
          autoComplete="off"
          autoCorrect="on"
          spellCheck
          enterKeyHint="send"
          aria-label="Mensagem do tema"
          className={[
            'min-w-[8rem] flex-1 rounded-lg border px-3 py-2 text-base sm:text-sm',
            listening
              ? 'border-violet-500 bg-white shadow-[0_0_0_3px_rgba(124,58,237,0.15)]'
              : fieldHighlight?.id === DRAFT_FIELD && fieldHighlight?.flash
                ? 'border-emerald-500 bg-white shadow-[0_0_0_3px_rgba(5,150,105,0.18)]'
                : 'border-slate-200',
          ].join(' ')}
        />
        {speechSupported && (
          <DictationMicButton
            listening={listening}
            disabled={sending || micDenied}
            onClick={() => toggleDictation(DRAFT_FIELD, draft)}
          />
        )}
        <button
          type="button"
          disabled={sending}
          onClick={() => send()}
          className="min-h-[44px] rounded-lg bg-chameleon px-4 py-2 text-sm font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-chameleon disabled:opacity-60 sm:min-h-0"
        >
          {sending ? 'Enviando' : 'Enviar'}
        </button>
      </div>
    </section>
  );
}
