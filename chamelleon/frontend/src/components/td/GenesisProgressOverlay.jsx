import { createPortal } from 'react-dom';
import { useAuth } from '../../context/AuthContext';
import { sectorContext } from '../../utils/businessContext';
import { GENESIS_PHASES } from '../../utils/managerText';

const TONE = {
  urgent: '#dc2626',
  ok: '#15803d',
  watch: '#b45309',
};

export default function GenesisProgressOverlay({
  visible,
  progress = 0,
  phaseIndex = 0,
  findings = [],
  onDismiss,
}) {
  const { sector, frameworkId } = useAuth();
  if (!visible || typeof document === 'undefined') return null;

  const copy = sectorContext(sector, frameworkId);
  const pct = Math.min(100, Math.max(0, Math.round(progress)));
  const current = Math.min(GENESIS_PHASES.length - 1, Math.max(0, phaseIndex));
  const sentence = phaseIndex >= GENESIS_PHASES.length ? 'Roadmap organizado.' : `${GENESIS_PHASES[current].title}…`;

  return createPortal(
    <div className="fixed inset-0 z-[10000] flex items-center justify-center bg-[#0c1a13]/40 p-4" role="presentation">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="genesis-progress-title"
        className="w-full max-w-[620px] overflow-hidden rounded-[22px] bg-white shadow-[0_24px_70px_rgba(12,59,34,0.25)]"
      >
        <div className="flex items-center gap-3.5 border-b border-[#e2efe5] bg-[#f0f7f2] px-6 py-5">
          <img
            src="/images/dexter-avatar.webp"
            alt="DeXter"
            className="h-14 w-14 rounded-full border-[3px] border-[#86efac] object-cover"
          />
          <div className="min-w-0 flex-1">
            <p className="text-xs font-bold text-[#166534]">Roadmap da {copy.place}</p>
            <h2 id="genesis-progress-title" className="font-display text-[22px] font-bold leading-tight text-[#0c3b22]">
              A DeXter está montando a trajetória
            </h2>
          </div>
        </div>
        <div className="flex flex-col gap-4 px-6 py-5">
          <div>
            <div className="flex justify-between text-[12.5px] font-bold">
              <span>{sentence}</span>
              <span className="text-[#15803d]">{pct}%</span>
            </div>
            <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-[#e7efe9]">
              <div className="h-full rounded-full bg-[#15803d]" style={{ width: `${pct}%` }} />
            </div>
          </div>
          <div className="flex flex-col gap-2.5">
            {GENESIS_PHASES.map((phase, index) => {
              const done = index < phaseIndex;
              const now = index === phaseIndex && phaseIndex < GENESIS_PHASES.length;
              return (
                <div key={phase.title} className="flex items-start gap-3">
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 text-xs font-extrabold text-white ${
                      done || now ? 'border-[#15803d] bg-[#15803d]' : 'border-[#cbd5d1] bg-white text-transparent'
                    }`}
                  >
                    {done ? '✓' : ''}
                  </span>
                  <div>
                    <p className={`text-sm font-bold ${done || now ? 'text-[#0c1a13]' : 'text-[#5d6b63]'}`}>{phase.title}</p>
                    <p className="text-[12.5px] text-[#4b5a52]">{phase.detail}</p>
                  </div>
                </div>
              );
            })}
          </div>
          <div className="flex flex-col gap-2 border-t border-[#eef1ed] pt-3.5">
            <p className="text-[11px] font-bold uppercase tracking-[0.08em] text-[#5d6b63]">
              O que a DeXter já encontrou na sua {copy.place}
            </p>
            {(findings.length ? findings : [{ text: 'A DeXter ainda está lendo os dados registrados.', tone: 'watch' }]).map((item) => (
              <div key={item.text} className="flex items-start gap-2.5 rounded-xl border border-[#eef1ed] bg-[#fbfcfa] px-3 py-2.5">
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: TONE[item.tone] || TONE.watch }} />
                <p className="text-[13px] leading-snug">{item.text}</p>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <span className="text-xs text-[#5d6b63]">Leva de 1 a 3 minutos. Pode fechar: a DeXter avisa quando terminar.</span>
            {onDismiss && (
              <button
                type="button"
                onClick={onDismiss}
                className="min-h-10 rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]"
              >
                Continuar em segundo plano
              </button>
            )}
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
