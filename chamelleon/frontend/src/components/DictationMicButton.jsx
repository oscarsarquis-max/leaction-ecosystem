import MicIcon from './icons/MicIcon';

export default function DictationMicButton({
  listening = false,
  disabled = false,
  onClick,
  ariaLabel,
  className = '',
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      aria-pressed={listening}
      aria-label={ariaLabel || (listening ? 'Parar de ouvir' : 'Falar')}
      className={[
        'flex min-h-[44px] shrink-0 items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-bold transition-colors touch-manipulation sm:min-h-0 sm:rounded-full sm:px-4 sm:py-2 sm:text-xs',
        'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700',
        listening
          ? 'border-red-400 bg-red-50 text-red-700 shadow-[0_0_0_3px_rgba(239,68,68,0.2)]'
          : 'border-violet-300 bg-violet-50 text-violet-900 active:bg-violet-100',
        disabled ? 'cursor-not-allowed opacity-45' : '',
        className,
      ].join(' ')}
    >
      <MicIcon className={listening ? 'h-5 w-5 animate-pulse' : 'h-5 w-5 sm:h-4 sm:w-4'} />
      <span>{listening ? 'Parar ditado' : 'Ditado por voz'}</span>
    </button>
  );
}
