import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ROLE_LED, ROLE_SYSADMIN } from '../config/rbac';
import { useAuth } from '../context/AuthContext';
import DictationMicButton from './DictationMicButton';
import { useVoiceDictation } from '../hooks/useVoiceDictation';
import { createDexterSuggestion, getDexterSuggestions, getDexterToday } from '../services/api';
import { microphoneDeniedText, watchMicrophonePermission } from '../utils/speechDevice';

const SUGGESTION_FIELD = 'dexter-sugestao';

const STATUS_LABEL = {
  nova: 'Nova',
  analisada: 'Analisada',
  virou_desafio: 'Virou iniciativa',
  descartada: 'Descartada',
};

function footerLift() {
  let lift = 0;
  document.querySelectorAll('body *').forEach((el) => {
    if (el.closest('[data-dexter]')) return;
    const style = window.getComputedStyle(el);
    if (style.position !== 'fixed') return;
    const rect = el.getBoundingClientRect();
    if (rect.width < window.innerWidth * 0.55) return;
    if (rect.height < 40 || rect.height > 220) return;
    if (window.innerHeight - rect.bottom > 8) return;
    if (rect.top < window.innerHeight * 0.45) return;
    lift = Math.max(lift, Math.round(rect.height) + 12);
  });
  return lift;
}

export default function DexterLauncher() {
  const { systemRole, activeTenant } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const visible = systemRole === ROLE_LED || (systemRole === ROLE_SYSADMIN && Boolean(activeTenant));
  const [open, setOpen] = useState(false);
  const [lift, setLift] = useState(0);
  const [items, setItems] = useState([]);
  const [plan, setPlan] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [text, setText] = useState('');
  const [aviso, setAviso] = useState('');
  const [erro, setErro] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [micDenied, setMicDenied] = useState(false);
  const {
    status: dictationStatus,
    isListening,
    activeFieldId,
    fieldHighlight,
    speechSupported,
    speechEnv,
    helpText,
    toggleDictation,
    stopDictation,
  } = useVoiceDictation({
    onValueChange: (_fieldId, value) => setText(value.slice(0, 1000)),
    disabled: enviando,
  });
  const listening = isListening && activeFieldId === SUGGESTION_FIELD;

  useEffect(() => watchMicrophonePermission(setMicDenied), []);

  useEffect(() => {
    if (/permita o microfone|permita microfone/i.test(dictationStatus)) setMicDenied(true);
  }, [dictationStatus]);

  useEffect(() => {
    if (!open && listening) stopDictation();
  }, [open, listening, stopDictation]);

  useEffect(() => {
    if (!visible) return undefined;
    let alive = true;
    getDexterToday()
      .then((resposta) => {
        if (!alive) return;
        setItems(resposta.items || []);
        setPlan(resposta.plan ?? null);
      })
      .catch(() => {
        if (alive) setItems([]);
      });
    getDexterSuggestions()
      .then((resposta) => {
        if (alive) setSuggestions(resposta.suggestions || []);
      })
      .catch(() => {
        if (alive) setSuggestions([]);
      });
    return () => {
      alive = false;
    };
  }, [visible, activeTenant?.id, location.pathname]);

  useEffect(() => {
    if (!open) return undefined;
    function onKey(event) {
      if (event.key === 'Escape') setOpen(false);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    if (!visible) return undefined;
    const measure = () => setLift((atual) => {
      const proximo = footerLift();
      return atual === proximo ? atual : proximo;
    });
    measure();
    const observer = new MutationObserver(measure);
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style'] });
    window.addEventListener('resize', measure);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [visible, location.pathname, open]);

  if (!visible) return null;

  const estreito = typeof window !== 'undefined' && window.matchMedia('(max-width: 639px)').matches;
  const borda = estreito ? 16 : 24;
  const count = items.length;
  const gratis = plan === 'gratuito' || plan === 'free';
  const recentes = suggestions.slice(0, 3);

  async function enviar(event) {
    event.preventDefault();
    if (listening) stopDictation();
    const texto = text.trim();
    if (!texto || enviando) return;
    setEnviando(true);
    setErro('');
    setAviso('');
    try {
      const resposta = await createDexterSuggestion(texto);
      setSuggestions(resposta.suggestions || []);
      setText('');
      setAviso(resposta.message || 'Recebido. A DeXter vai analisar sua sugestão.');
    } catch (err) {
      setErro(err.message || 'Não foi possível enviar a sugestão.');
    } finally {
      setEnviando(false);
    }
  }

  function abrirAcao(href) {
    setOpen(false);
    if (href) navigate(href);
  }

  return (
    <div
      data-dexter="true"
      className="fixed z-[35] flex flex-col items-end"
      style={{ right: borda, bottom: borda + lift }}
    >
      {open && (
        <section
          className="mb-3 flex max-h-[70vh] w-[min(360px,calc(100vw-32px))] flex-col overflow-hidden rounded-[20px] border border-[#cfe3d5] bg-white shadow-[0_18px_50px_rgba(12,59,34,0.18)] max-sm:fixed max-sm:inset-x-0 max-sm:mb-0 max-sm:w-auto max-sm:rounded-b-none"
          style={estreito ? { bottom: 88 + lift } : undefined}
          aria-label="DeXter"
        >
          <header className="flex items-center gap-3 border-b border-[#e2efe5] bg-[#f0f7f2] px-4 py-3.5">
            <img
              src="/images/dexter-avatar.webp"
              alt=""
              className="h-[42px] w-[42px] rounded-full border-2 border-[#86efac] object-cover"
            />
            <div className="min-w-0 flex-1">
              <p className="font-display text-base font-bold tracking-tight text-[#0c3b22]">DeXter</p>
              <p className="text-xs text-[#166534]">Sua consultora de transformação digital</p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Fechar a DeXter"
              className="flex h-8 w-8 items-center justify-center rounded-[10px] border border-[#cfe3d5] bg-white text-[#166534]"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6 6 18" />
              </svg>
            </button>
          </header>
          <div className="flex flex-col gap-3 overflow-y-auto px-4 py-3.5">
            {gratis ? (
              <p className="text-sm text-slate-700">DeXter faz parte do Plano Profissional</p>
            ) : (
              <>
                <p className="flex items-center gap-2 text-xs text-[#4b5a52]">
                  <span className="h-2 w-2 shrink-0 rounded-full bg-[#15803d]" aria-hidden="true" />
                  Estratégico e Tático atuando no diagnóstico e na trajetória
                </p>
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Hoje na escola</p>
                {items.length === 0 ? (
                  <p className="text-sm text-slate-600">Tudo em dia por aqui.</p>
                ) : (
                  items.map((item) => (
                    <article key={`${item.kind}-${item.href}`} className="flex flex-col gap-2 rounded-xl border border-[#eef1ed] px-3 py-2.5">
                      <p className="text-[13px] leading-snug text-slate-800">{item.text}</p>
                      {item.action_label && item.href ? (
                        <button
                          type="button"
                          onClick={() => abrirAcao(item.href)}
                          className="self-start rounded-lg border border-[#b9dcc3] px-2.5 py-1 text-sm font-semibold text-[#166534]"
                        >
                          {item.action_label}
                        </button>
                      ) : null}
                    </article>
                  ))
                )}
                <form onSubmit={enviar} className="flex flex-col gap-2">
                  <label htmlFor="dexter-sugestao" className="text-xs font-bold text-[#33433a]">
                    Sugira uma iniciativa à DeXter
                  </label>
                  {speechSupported && !micDenied ? (
                    <p className="text-xs leading-relaxed text-slate-500">{helpText}</p>
                  ) : (
                    <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      {micDenied ? microphoneDeniedText(speechEnv) : helpText}
                    </p>
                  )}
                  {listening && (
                    <p
                      className="rounded-xl border border-red-200 bg-gradient-to-r from-red-50 to-violet-50 px-3 py-2 text-sm font-semibold text-[#4A2E80]"
                      role="status"
                      aria-live="polite"
                    >
                      Ouvindo. {dictationStatus || 'Fale e corrija o texto antes de enviar.'}
                    </p>
                  )}
                  <div className="flex flex-col gap-2">
                    <input
                      id="dexter-sugestao"
                      value={text}
                      maxLength={1000}
                      onChange={(event) => setText(event.target.value)}
                      placeholder="Ex.: as famílias não leem os comunicados"
                      autoComplete="off"
                      autoCorrect="on"
                      spellCheck
                      enterKeyHint="send"
                      className={[
                        'w-full rounded-[10px] border px-3 py-2 text-base outline-none sm:text-[13px]',
                        listening
                          ? 'border-violet-500 shadow-[0_0_0_3px_rgba(124,58,237,0.15)]'
                          : fieldHighlight?.id === SUGGESTION_FIELD && fieldHighlight?.flash
                            ? 'border-emerald-500 shadow-[0_0_0_3px_rgba(5,150,105,0.18)]'
                            : 'border-[#b9dcc3]',
                      ].join(' ')}
                    />
                    <div className="flex items-center gap-2">
                      {speechSupported && (
                        <DictationMicButton
                          tone="green"
                          listening={listening}
                          disabled={enviando || micDenied}
                          onClick={() => toggleDictation(SUGGESTION_FIELD, text)}
                        />
                      )}
                      <button
                        type="submit"
                        aria-label="Enviar à DeXter"
                        disabled={enviando}
                        className="flex min-h-[44px] w-10 items-center justify-center rounded-[10px] bg-[#15803d] text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#15803d] disabled:opacity-60 sm:min-h-0"
                      >
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <path d="M4 12l16-8-6 16-2-7z" />
                        </svg>
                      </button>
                    </div>
                  </div>
                </form>
                {aviso ? <p className="text-sm text-[#166534]">{aviso}</p> : null}
                {erro ? <p className="text-sm text-red-700">{erro}</p> : null}
                {recentes.length > 0 && (
                  <ul className="space-y-1.5">
                    {recentes.map((item) => (
                      <li key={item.id} className="text-xs text-slate-600">
                        <span className="font-semibold text-slate-700">{STATUS_LABEL[item.status] || item.status}</span>
                        {' · '}
                        {item.text}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
        </section>
      )}
      <button
        type="button"
        onClick={() => setOpen((atual) => !atual)}
        aria-label="Abrir a DeXter"
        className="relative h-16 w-16 rounded-full border-[3px] border-white bg-[#15803d] p-0 shadow-[0_10px_28px_rgba(12,59,34,0.35),0_0_0_3px_#86efac] max-sm:h-14 max-sm:w-14"
      >
        <img src="/images/dexter-avatar.webp" alt="" className="h-full w-full rounded-full object-cover" />
        {count > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full border-2 border-white bg-red-600 px-1 text-[11px] font-bold text-white">
            {count}
          </span>
        )}
        <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-[#0c3b22] px-2 py-0.5 font-display text-[10.5px] font-bold tracking-wide text-white">
          DeXter
        </span>
      </button>
    </div>
  );
}
