import { useEffect, useMemo, useRef, useState } from 'react';
import DictationMicButton from '../DictationMicButton';
import { useVoiceDictation } from '../../hooks/useVoiceDictation';
import { sendAssessmentConversation } from '../../services/api';
import { microphoneDeniedText, watchMicrophonePermission } from '../../utils/speechDevice';

const DRAFT_FIELD = 'assessment-conversation';

let bootTask = null;
let bootMounts = 0;

function themeKey(item) {
  return `${item.dimension_key || ''}|${item.domain_key || ''}`;
}

function themeTitle(item) {
  if (item.dimension_label && item.domain_label) {
    return `${item.dimension_label} · ${item.domain_label}`;
  }
  return item.theme_label || 'Tema';
}

function renderChat(content) {
  const parts = String(content || '').split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    return <span key={index}>{part}</span>;
  });
}

function stateCopy(row) {
  if (row.state === 'inferida') return 'A DeXter entendeu';
  if (row.state === 'confirmada') return 'Confirmada';
  if (row.state === 'manual') return 'Você ajustou';
  return 'Aguardando';
}

export default function AssessmentConversation({
  dimensions,
  onApplied,
  onThemeState,
  onAdjust,
}) {
  const themes = useMemo(() => {
    const map = new Map();
    for (const dimension of dimensions || []) {
      for (const item of dimension.items || []) {
        const key = themeKey(item);
        if (!map.has(key)) {
          map.set(key, {
            key,
            label: themeTitle(item),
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

  const [history, setHistory] = useState([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [micDenied, setMicDenied] = useState(false);
  const [coverage, setCoverage] = useState(null);
  const [themeForm, setThemeForm] = useState([]);
  const [awaitingConfirm, setAwaitingConfirm] = useState(false);
  const [chooserOpen, setChooserOpen] = useState(false);
  const [pane, setPane] = useState('conversa');
  const historyRef = useRef([]);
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

  function applyTurn(data, previous, message) {
    const next = [...previous];
    if (message) next.push({ role: 'user', content: message });
    if (data.reply) next.push({ role: 'assistant', content: data.reply });
    historyRef.current = next;
    setHistory(next);
    setThemeForm(data.theme_form || []);
    setCoverage(data.coverage || null);
    setAwaitingConfirm(Boolean(data.awaiting_confirm));
    if (onApplied) onApplied(data.updated_items || []);
    if (onThemeState) onThemeState(data.theme_form || []);
    return data;
  }

  async function send(text, choice) {
    if (sending && text !== '') return null;
    if (listening) stopDictation();
    const message = (text ?? draft).trim();
    const previous = historyRef.current;
    setSending(true);
    setError('');
    if (message) setDraft('');
    try {
      const data = await sendAssessmentConversation({
        message,
        history: previous,
        dimension_key: choice?.dimension_key || undefined,
        domain_key: choice?.domain_key || undefined,
      });
      return applyTurn(data, previous, message);
    } catch (err) {
      setError(err.message || 'Não foi possível conversar agora.');
      return null;
    } finally {
      setSending(false);
    }
  }

  const sendRef = useRef(send);
  sendRef.current = send;

  useEffect(() => {
    if (!themes.length) return undefined;
    bootMounts += 1;
    let alive = true;
    const task = bootTask || sendRef.current('');
    bootTask = task;
    Promise.resolve(task).then((data) => {
      if (alive && data) applyTurn(data, [], '');
    });
    return () => {
      alive = false;
      bootMounts -= 1;
      window.setTimeout(() => {
        if (bootMounts === 0) bootTask = null;
      }, 2000);
    };
    // A abertura acontece uma vez, quando os temas do framework chegam.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [themes.length]);

  if (!themes.length) return null;

  const progress = coverage?.theme_index
    ? `Tema ${coverage.theme_index} de ${coverage.theme_count} · ${coverage.answered} de ${coverage.total} perguntas`
    : 'A DeXter conduz a entrevista.';

  function adjust(row, optionIndex) {
    setThemeForm((current) => current.map((item) => (
      item.id === row.id
        ? {
            ...item,
            state: 'manual',
            origem: 'manual',
            option_index: optionIndex,
            selected_value: item.options?.[optionIndex]?.grade,
            grade_label: item.options?.[optionIndex]?.label,
          }
        : item
    )));
    if (onAdjust) onAdjust(row.id, optionIndex);
  }

  const chat = (
    <div>
      <div className="max-h-80 space-y-3 overflow-y-auto rounded-lg bg-slate-50 px-3 py-3">
        {history.length === 0 && (
          <p className="text-sm text-slate-500">A DeXter está abrindo a entrevista.</p>
        )}
        {history.map((turn, index) => (
          <p
            key={`${turn.role}-${index}`}
            className={
              turn.role === 'user'
                ? 'ml-8 whitespace-pre-wrap rounded-lg bg-chameleon/10 px-3 py-2 text-sm text-slate-800'
                : 'mr-8 whitespace-pre-wrap rounded-lg bg-white px-3 py-2 text-sm text-slate-700 shadow-sm'
            }
          >
            {renderChat(turn.content)}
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
      <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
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
          placeholder="Responda com as suas palavras"
          autoComplete="off"
          autoCorrect="on"
          spellCheck
          enterKeyHint="send"
          aria-label="Resposta para a DeXter"
          className={[
            'w-full rounded-lg border px-3 py-2 text-base sm:min-w-[8rem] sm:flex-1 sm:text-sm',
            listening
              ? 'border-violet-500 bg-white shadow-[0_0_0_3px_rgba(124,58,237,0.15)]'
              : fieldHighlight?.id === DRAFT_FIELD && fieldHighlight?.flash
                ? 'border-emerald-500 bg-white shadow-[0_0_0_3px_rgba(5,150,105,0.18)]'
                : 'border-slate-200',
          ].join(' ')}
        />
        <div className="flex gap-2">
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
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {awaitingConfirm && (
          <button
            type="button"
            disabled={sending}
            onClick={() => send('confere')}
            className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-60"
          >
            Confere
          </button>
        )}
        <button type="button" disabled={sending} onClick={() => send('pular')} className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600 disabled:opacity-60">
          Pular
        </button>
        <button type="button" disabled={sending} onClick={() => send('voltar')} className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600 disabled:opacity-60">
          Voltar
        </button>
        <button type="button" disabled={sending} onClick={() => send('parar por hoje')} className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600 disabled:opacity-60">
          Parar por hoje
        </button>
      </div>
    </div>
  );

  const form = (
    <div className="space-y-3" data-theme-form>
      <p className="text-sm font-medium text-slate-700">{coverage?.theme_label || 'Tema atual'}</p>
      {themeForm.map((row) => (
        <article
          key={row.id}
          data-focus={row.focused ? 'true' : 'false'}
          className={[
            'rounded-lg border px-3 py-3',
            row.focused ? 'border-chameleon bg-chameleon/5 ring-2 ring-chameleon/40' : 'border-slate-200',
          ].join(' ')}
        >
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{row.temporal_label}</p>
          <h4 className="mt-1 text-sm font-medium text-slate-800">{row.question_text}</h4>
          <p className="mt-2 text-xs font-semibold text-slate-600">{stateCopy(row)}</p>
          {row.grade_label && (
            <p className="mt-1 text-sm text-slate-800">
              Nível {row.selected_value} · {row.grade_label}
            </p>
          )}
          {row.justification && (
            <p className="mt-1 text-xs text-slate-500">“{row.justification}”</p>
          )}
          <div className="mt-2 flex flex-wrap gap-1">
            {(row.options || []).map((option, optionIndex) => {
              const selected = row.option_index === optionIndex || row.grade_label === option.label && row.selected_value === option.grade;
              return (
                <button
                  key={`${row.id}-${option.grade}`}
                  type="button"
                  onClick={() => adjust(row, optionIndex)}
                  className={[
                    'rounded-md border px-2 py-1 text-xs',
                    selected ? 'border-chameleon bg-chameleon/10 font-semibold text-chameleon-dark' : 'border-slate-200 text-slate-600',
                  ].join(' ')}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </article>
      ))}
      {themeForm.length === 0 && (
        <p className="text-sm text-slate-500">As perguntas deste tema aparecem aqui.</p>
      )}
    </div>
  );

  return (
    <section data-interview className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wider text-chameleon">Entrevista</p>
      <h3 className="mt-1 text-lg font-semibold text-slate-800">A DeXter conduz o diagnóstico</h3>
      <p className="mt-2 text-sm text-slate-600" data-progress>{progress}</p>
      {coverage?.theme_label && (
        <p className="text-sm font-medium text-slate-800">{coverage.theme_label}</p>
      )}
      <p className="mt-2 text-sm text-slate-500">
        {canSpeak ? 'Fale ou escreva.' : 'Escreva.'}
        {' '}
        A nota aparece no formulário ao lado quando a sua fala sustenta a resposta.
        O formulário completo continua abaixo.
      </p>
      {canSpeak ? (
        <p className="mt-2 text-sm text-slate-500">{helpText}</p>
      ) : (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {micDenied ? microphoneDeniedText(speechEnv) : helpText}
        </p>
      )}

      <div className="mt-4 flex gap-2 lg:hidden">
        <button
          type="button"
          onClick={() => setPane('conversa')}
          className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${pane === 'conversa' ? 'bg-chameleon text-white' : 'border border-slate-200 text-slate-600'}`}
        >
          Conversa
        </button>
        <button
          type="button"
          onClick={() => setPane('formulario')}
          className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${pane === 'formulario' ? 'bg-chameleon text-white' : 'border border-slate-200 text-slate-600'}`}
        >
          Formulário
        </button>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div className={pane === 'conversa' ? 'block' : 'hidden lg:block'}>{chat}</div>
        <div className={pane === 'formulario' ? 'block' : 'hidden lg:block'}>{form}</div>
      </div>

      <button
        type="button"
        onClick={() => setChooserOpen((open) => !open)}
        className="mt-4 text-xs text-slate-500 underline"
      >
        Escolher um tema
      </button>
      {chooserOpen && (
        <div className="mt-3 max-h-64 space-y-3 overflow-y-auto rounded-lg border border-slate-100 px-3 py-3">
          {themes.map((theme) => (
            <div key={theme.key}>
              <button
                type="button"
                className="text-left text-sm font-semibold text-chameleon-dark"
                onClick={() => {
                  historyRef.current = [];
                  setHistory([]);
                  setChooserOpen(false);
                  send('', theme);
                }}
              >
                {theme.label}
              </button>
              <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">
                {theme.items.map((item) => (
                  <li key={item.id}>
                    {item.temporal_label ? `${item.temporal_label}: ` : ''}
                    {item.question_text}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
