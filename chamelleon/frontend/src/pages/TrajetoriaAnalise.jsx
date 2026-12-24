import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { apiRequest } from '../services/api';

export default function TrajetoriaAnalise() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [board, setBoard] = useState(null);
  const [exit, setExit] = useState('iniciativa');
  const [title, setTitle] = useState('');
  const [question, setQuestion] = useState('');
  const [metric, setMetric] = useState('');
  const [krId, setKrId] = useState('');
  const [blockId, setBlockId] = useState('');
  const [owner, setOwner] = useState('');
  const [pattern, setPattern] = useState('');
  const [reason, setReason] = useState('');
  const [whys, setWhys] = useState(['', '', '', '', '']);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiRequest('/td/desafios')
      .then((data) => {
        setBoard(data);
        const card = [...(data.cards || []), ...(data.backlog || [])].find((item) => item.id === id);
        if (card) {
          setTitle(card.title || '');
          setQuestion(card.question || '');
          setMetric(card.metric || '');
          setKrId(card.kr_id || '');
          setBlockId(card.block_id || data.blocks?.[0]?.id || '');
        }
      })
      .catch((err) => setError(err.message || 'Não foi possível abrir a análise.'));
  }, [id]);

  const card = [...(board?.cards || []), ...(board?.backlog || [])].find((item) => item.id === id);
  const occurrence = card?.origin === 'Gemba';

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/td/desafios/${id}/analisar`, {
        method: 'POST',
        body: JSON.stringify({
          exit,
          title,
          question,
          metric,
          kr_id: krId,
          block_id: blockId,
          owner_name: owner,
          pattern,
          reason,
          whys,
        }),
      });
      navigate('/trajetoria');
    } catch (err) {
      setError(err.message || 'Não foi possível concluir a análise.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-5 px-4 py-6 text-[#0c1a13] md:px-8">
      <Link to="/trajetoria" className="text-sm font-bold text-[#0f5132]">Voltar ao quadro</Link>
      <h1 className="font-display text-3xl">Análise do Kaizen</h1>
      {card && <p className="text-sm text-[#4b5a52]">{card.priority_reason || card.from}</p>}
      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      <form onSubmit={submit} className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section className="rounded-2xl border border-[#e2e7e1] bg-white p-5">
          <h2 className="font-display text-lg font-bold">{card?.title || 'Entrada do Kaizen'}</h2>
          {occurrence && (
            <div className="mt-4 flex flex-col gap-3">
              <p className="text-sm font-bold">5 porquês</p>
              {whys.map((value, index) => (
                <label key={index} className="text-sm font-semibold">
                  Por quê {index + 1}
                  <input className="mt-1 w-full rounded-lg border px-3 py-2" value={value} onChange={(event) => setWhys((current) => current.map((item, itemIndex) => (itemIndex === index ? event.target.value : item)))} />
                </label>
              ))}
            </div>
          )}
        </section>
        <section className="rounded-2xl border border-[#e2e7e1] bg-white p-5">
          <p className="font-display text-lg font-bold">Destino</p>
          {[
            ['iniciativa', 'Virar iniciativa', 'Vai para A fazer com dono, resultado-chave e bloco de construção.'],
            ['padrao', 'Resolver como padrão', 'Uma regra nova resolve. Vai para Feito.'],
            ['descartar', 'Descartar', 'O motivo fica registrado para quem sugeriu.'],
          ].map(([key, label, hint]) => (
            <button key={key} type="button" onClick={() => setExit(key)} className={`mt-2 w-full rounded-xl border p-3 text-left ${exit === key ? 'border-[#15803d] bg-[#f0f7f2]' : 'border-[#e2e7e1]'}`}>
              <span className="block text-sm font-extrabold">{label}</span>
              <span className="text-[12px] text-[#4b5a52]">{hint}</span>
            </button>
          ))}
          {exit === 'iniciativa' && (
            <div className="mt-3 flex flex-col gap-2">
              <label className="text-sm font-semibold">Título pelo valor<input className="mt-1 w-full rounded-lg border px-3 py-2" value={title} onChange={(event) => setTitle(event.target.value)} required /></label>
              <label className="text-sm font-semibold">Como poderíamos…?<input className="mt-1 w-full rounded-lg border px-3 py-2" value={question} onChange={(event) => setQuestion(event.target.value)} /></label>
              <label className="text-sm font-semibold">Métrica de sucesso<input className="mt-1 w-full rounded-lg border px-3 py-2" value={metric} onChange={(event) => setMetric(event.target.value)} /></label>
              <label className="text-sm font-semibold">Resultado-chave
                <select className="mt-1 w-full rounded-lg border px-3 py-2" value={krId} onChange={(event) => setKrId(event.target.value)} required>
                  <option value="">Escolha</option>
                  {(board?.krs || []).map((group) => (
                    <optgroup key={group.id} label={group.label}>
                      {group.items.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Bloco de construção
                <select className="mt-1 w-full rounded-lg border px-3 py-2" value={blockId} onChange={(event) => setBlockId(event.target.value)} required>
                  <option value="">Escolha</option>
                  {(board?.blocks || []).map((block) => (
                    <option key={block.id} value={block.id}>{block.name}{block.dimension ? ` · ${block.dimension} × ${block.domain}` : ''}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">Dono<input className="mt-1 w-full rounded-lg border px-3 py-2" value={owner} onChange={(event) => setOwner(event.target.value)} required /></label>
            </div>
          )}
          {exit === 'padrao' && (
            <label className="mt-3 block text-sm font-semibold">O padrão novo<textarea className="mt-1 w-full rounded-lg border px-3 py-2" value={pattern} onChange={(event) => setPattern(event.target.value)} required /></label>
          )}
          {exit === 'descartar' && (
            <label className="mt-3 block text-sm font-semibold">Motivo<textarea className="mt-1 w-full rounded-lg border px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)} required /></label>
          )}
          <button type="submit" disabled={busy} className="mt-4 w-full rounded-[10px] bg-[#15803d] px-3 py-2 text-sm font-bold text-white">Concluir análise</button>
        </section>
      </form>
    </div>
  );
}
