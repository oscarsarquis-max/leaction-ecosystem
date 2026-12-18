import { useCallback, useEffect, useRef, useState } from 'react';
import { getTdGenesisStatus } from '../services/tdApi';
import { genesisPhaseIndex } from '../utils/managerText';

const POLL_MS = 2500;
const PHASE_PROGRESS = [18, 42, 66, 88, 100];

export function useGenesisProgress({ onComplete, onError } = {}) {
  const [active, setActive] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [progress, setProgress] = useState(PHASE_PROGRESS[0]);
  const [phaseIndex, setPhaseIndex] = useState(0);
  const [findings, setFindings] = useState([]);

  const pollTimerRef = useRef(null);
  const finishedRef = useRef(false);

  const stopTimers = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const finishSuccess = useCallback(async () => {
    if (finishedRef.current) return;
    finishedRef.current = true;
    stopTimers();
    setPhaseIndex(4);
    setProgress(100);
    setTimeout(() => {
      setActive(false);
      onComplete?.();
    }, 900);
  }, [onComplete, stopTimers]);

  const finishError = useCallback(
    (message) => {
      if (finishedRef.current) return;
      finishedRef.current = true;
      stopTimers();
      setActive(false);
      onError?.(message || 'A DeXter não conseguiu montar o roadmap. Tente novamente.');
    },
    [onError, stopTimers],
  );

  const applyStatus = useCallback((data) => {
    const index = genesisPhaseIndex(data?.fase_atual, data?.status_ia);
    setPhaseIndex(index);
    setProgress(PHASE_PROGRESS[Math.min(index, PHASE_PROGRESS.length - 1)]);
    if (Array.isArray(data?.achados) && data.achados.length) {
      setFindings(data.achados);
    }
  }, []);

  const pollOnce = useCallback(async () => {
    try {
      const data = await getTdGenesisStatus();
      if (!data) return;
      applyStatus(data);
      if (data.erro) {
        finishError('A DeXter não conseguiu montar o roadmap. Tente novamente.');
        return;
      }
      if (data.plano_pronto) {
        await finishSuccess();
      }
    } catch {
      // O pedido principal ainda pode estar em andamento.
    }
  }, [applyStatus, finishError, finishSuccess]);

  const startTimers = useCallback(() => {
    pollOnce();
    pollTimerRef.current = setInterval(pollOnce, POLL_MS);
  }, [pollOnce]);

  const start = useCallback(
    (runGenerate) => {
      finishedRef.current = false;
      setHidden(false);
      setActive(true);
      setPhaseIndex(0);
      setProgress(PHASE_PROGRESS[0]);
      setFindings([]);
      startTimers();

      Promise.resolve()
        .then(() => runGenerate?.())
        .then(() => pollOnce())
        .catch((err) => {
          finishError(err?.message || 'A DeXter não conseguiu montar o roadmap. Tente novamente.');
        });
    },
    [finishError, pollOnce, startTimers],
  );

  const resume = useCallback(() => {
    if (active || finishedRef.current) return;
    finishedRef.current = false;
    setHidden(false);
    setActive(true);
    setPhaseIndex(1);
    setProgress(PHASE_PROGRESS[1]);
    startTimers();
  }, [active, startTimers]);

  useEffect(() => () => stopTimers(), [stopTimers]);

  return {
    active,
    visible: active && !hidden,
    progress,
    phaseIndex,
    findings,
    start,
    resume,
    dismiss: () => setHidden(true),
    stop: () => {
      finishedRef.current = true;
      stopTimers();
      setActive(false);
    },
  };
}
