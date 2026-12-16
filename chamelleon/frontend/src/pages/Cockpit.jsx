import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import SectorReference from '../components/SectorReference';
import { getCockpit, getCockpitCell } from '../services/api';
import { createTdSprint } from '../services/tdApi';

const LEITURAS = [
  { id: 'presente', label: 'Presente' },
  { id: 'urgencia', label: 'Urgência' },
  { id: 'prioridade', label: 'Prioridade' },
];

function numero(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString('pt-BR', { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

function primeiroNome(nome) {
  const texto = (nome || '').trim();
  return texto ? texto.split(/\s+/)[0] : 'líder';
}

function saudacao(agora = new Date()) {
  const hora = agora.getHours();
  if (hora < 12) return 'Bom dia';
  if (hora < 18) return 'Boa tarde';
  return 'Boa noite';
}

function Spark({ series }) {
  const pontos = (series || []).filter((item) => item.value != null);
  if (pontos.length < 2) return null;
  const valores = pontos.map((item) => Number(item.value));
  const min = Math.min(...valores);
  const max = Math.max(...valores);
  const span = max - min || 1;
  const d = valores
    .map((value, index) => {
      const x = (index / (valores.length - 1)) * 96 + 2;
      const y = 28 - ((value - min) / span) * 22;
      return `${index === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(' ');
  return (
    <svg viewBox="0 0 100 32" className="mt-2 h-8 w-full" aria-hidden="true">
      <path d={d} fill="none" stroke="#0f766e" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function Anel({ pct }) {
  const valor = pct == null ? 0 : Math.max(0, Math.min(100, Number(pct)));
  const raio = 16;
  const comp = 2 * Math.PI * raio;
  return (
    <svg viewBox="0 0 40 40" className="h-10 w-10" aria-hidden="true">
      <circle cx="20" cy="20" r={raio} fill="none" stroke="#e2e8f0" strokeWidth="4" />
      <circle
        cx="20"
        cy="20"
        r={raio}
        fill="none"
        stroke="#0f766e"
        strokeWidth="4"
        strokeDasharray={`${(valor / 100) * comp} ${comp}`}
        strokeLinecap="round"
        transform="rotate(-90 20 20)"
      />
    </svg>
  );
}

function Jornada({ history, meta }) {
  const pontos = (history || []).filter((item) => item.score_global != null);
  if (pontos.length === 0) {
    return <p className="text-sm text-slate-500">Ainda não há rodada concluída.</p>;
  }
  const largura = 640;
  const altura = 220;
  const esquerda = 36;
  const direita = 16;
  const topo = 24;
  const base = 188;
  const xDe = (index) =>
    esquerda + (pontos.length === 1 ? (largura - esquerda - direita) / 2 : (index / (pontos.length - 1)) * (largura - esquerda - direita));
  const yDe = (score) => base - (Number(score) / 5) * (base - topo);
  const linha = pontos.map((item, index) => `${index === 0 ? 'M' : 'L'}${xDe(index)} ${yDe(item.score_global)}`).join(' ');
  const area = `${linha} L${xDe(pontos.length - 1)} ${base} L${xDe(0)} ${base} Z`;
  const metaY = meta == null ? null : yDe(meta);
  return (
    <svg viewBox={`0 0 ${largura} ${altura}`} className="h-56 w-full">
      {[0, 1, 2, 3, 4, 5].map((marca) => (
        <g key={marca}>
          <line x1={esquerda} x2={largura - direita} y1={yDe(marca)} y2={yDe(marca)} stroke="#e2e8f0" />
          <text x="0" y={yDe(marca) + 4} className="fill-slate-400" fontSize="11">{marca}</text>
        </g>
      ))}
      {metaY != null && (
        <g>
          <line x1={esquerda} x2={largura - direita} y1={metaY} y2={metaY} stroke="#0f766e" strokeDasharray="5 4" />
          <text x={largura - direita} y={metaY - 6} textAnchor="end" fontSize="11" className="fill-teal-800">Meta da próxima rodada</text>
        </g>
      )}
      <path d={area} fill="#ccfbf1" opacity="0.85" />
      <path d={linha} fill="none" stroke="#0f766e" strokeWidth="2.5" />
      {pontos.map((item, index) => (
        <g key={item.submission_id || index}>
          <circle cx={xDe(index)} cy={yDe(item.score_global)} r="4" fill="#0f766e" />
          {item.framework_changed && (
            <text x={xDe(index)} y={yDe(item.score_global) - 12} textAnchor="middle" fontSize="10" className="fill-slate-500">
              {`framework ${item.framework_name || ''} →`}
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}

function Radar({ dimensions }) {
  const itens = dimensions || [];
  if (!itens.length) return <p className="text-sm text-slate-500">O framework ainda não tem dimensões.</p>;
  const cx = 110;
  const cy = 110;
  const raio = 78;
  const angulo = (index) => -Math.PI / 2 + (index * 2 * Math.PI) / itens.length;
  const ponto = (index, valor) => {
    const nota = valor == null ? 0 : Number(valor) / 5;
    return [cx + Math.cos(angulo(index)) * raio * nota, cy + Math.sin(angulo(index)) * raio * nota];
  };
  const poligono = (campo) => itens.map((_, index) => ponto(index, itens[index][campo]).join(',')).join(' ');
  const metas = itens.map((item, index) => (item.target == null ? null : ponto(index, item.target)));
  const todasAsMetas = metas.length > 0 && metas.every(Boolean);
  const setor = itens.map((item) => (item.sector?.kind === 'setor' ? item.sector.value : null));
  const todoSetor = setor.length > 0 && setor.every((valor) => valor != null);
  return (
    <svg viewBox="0 0 220 220" className="mx-auto h-52 w-52" role="img" aria-label="Presente, meta e mediana do setor por dimensão">
      {[0.25, 0.5, 0.75, 1].map((fator) => (
        <polygon
          key={fator}
          points={itens.map((_, index) => {
            const [x, y] = [cx + Math.cos(angulo(index)) * raio * fator, cy + Math.sin(angulo(index)) * raio * fator];
            return `${x},${y}`;
          }).join(' ')}
          fill="none"
          stroke="#e2e8f0"
        />
      ))}
      {todasAsMetas && (
        <polygon points={metas.map((par) => par.join(',')).join(' ')} fill="#dbeafe" opacity="0.7" stroke="#1d4ed8" />
      )}
      {!todasAsMetas && metas.map((par, index) => (
        par && <circle key={index} cx={par[0]} cy={par[1]} r="3.5" fill="#1d4ed8" />
      ))}
      <polygon points={poligono('present')} fill="#ccfbf1" opacity="0.85" stroke="#0f766e" />
      {todoSetor && (
        <polygon
          points={setor.map((valor, index) => ponto(index, valor).join(',')).join(' ')}
          fill="none"
          stroke="#94a3b8"
          strokeDasharray="4 3"
          strokeWidth="2"
        />
      )}
      {!todoSetor && setor.map((valor, index) => (
        valor != null && <circle key={`setor-${index}`} cx={ponto(index, valor)[0]} cy={ponto(index, valor)[1]} r="3" fill="#94a3b8" />
      ))}
    </svg>
  );
}

function corDaCelula(valor, leitura) {
  if (valor == null) return '#f8fafc';
  const nota = Number(valor);
  const intensidade = leitura === 'prioridade' ? Math.min(1, nota / 8) : Math.min(1, nota / 5);
  if (leitura === 'urgencia') return `rgba(109, 40, 217, ${0.12 + intensidade * 0.55})`;
  if (leitura === 'prioridade') return `rgba(234, 88, 12, ${0.12 + intensidade * 0.6})`;
  return `rgba(15, 118, 110, ${0.12 + intensidade * 0.55})`;
}

function nomeDoDominio(cockpit, bruto) {
  const achado = (cockpit?.matrix?.domains || []).find((item) => item.key === bruto);
  return achado?.name || bruto || '—';
}

function valorDaLeitura(cell, leitura) {
  if (!cell) return null;
  if (leitura === 'urgencia') return cell.urgency;
  if (leitura === 'prioridade') return cell.priority;
  return cell.pres;
}

export default function Cockpit() {
  const { userName } = useAuth();
  const navigate = useNavigate();
  const [cockpit, setCockpit] = useState(null);
  const [erro, setErro] = useState('');
  const [leitura, setLeitura] = useState('presente');
  const [celula, setCelula] = useState(null);
  const [detalhe, setDetalhe] = useState(null);
  const [detalheErro, setDetalheErro] = useState('');
  const [funcao, setFuncao] = useState(null);
  const [criando, setCriando] = useState(false);
  const [aviso, setAviso] = useState('');

  useEffect(() => {
    let ativo = true;
    getCockpit()
      .then((resposta) => {
        if (ativo) setCockpit(resposta.cockpit || resposta);
      })
      .catch((err) => {
        if (ativo) setErro(err.message || 'Não foi possível abrir o painel.');
      });
    return () => {
      ativo = false;
    };
  }, []);

  useEffect(() => {
    if (!celula) {
      setDetalhe(null);
      return undefined;
    }
    let ativo = true;
    setDetalheErro('');
    getCockpitCell(celula.dimension_key, celula.domain_key)
      .then((resposta) => {
        if (ativo) setDetalhe(resposta.cell || resposta);
      })
      .catch((err) => {
        if (ativo) setDetalheErro(err.message || 'Não foi possível abrir a célula.');
      });
    return () => {
      ativo = false;
    };
  }, [celula]);

  const escola = cockpit?.education === true;
  const lugar = escola ? 'escola' : 'empresa';
  const sinais = (cockpit?.dexter_today || []).length;
  const delta = cockpit?.maturity?.delta_prev;
  const fraseDelta = delta == null
    ? `Ainda não há rodada anterior para comparar. ${sinais} ${sinais === 1 ? 'decisão espera' : 'decisões esperam'} por você.`
    : `A ${lugar} evoluiu ${delta >= 0 ? '+' : ''}${numero(delta)} desde a última rodada. ${sinais} ${sinais === 1 ? 'decisão espera' : 'decisões esperam'} por você.`;
  const matriz = cockpit?.matrix;
  const equipe = cockpit?.team;
  const funcaoAberta = useMemo(
    () => (equipe?.roles || []).find((item) => item.role === funcao) || null,
    [equipe, funcao],
  );
  const origens = useMemo(() => {
    const lista = cockpit?.challenges || [];
    const nomes = [];
    lista.forEach((item) => {
      const nome = item.origin || 'Roadmap';
      if (!nomes.includes(nome)) nomes.push(nome);
    });
    return nomes;
  }, [cockpit]);
  const [origem, setOrigem] = useState(null);
  const origemAtiva = origem || origens[0] || null;
  const desafios = (cockpit?.challenges || []).filter((item) => !origemAtiva || item.origin === origemAtiva);

  async function transformar(bloco) {
    if (!detalhe || !bloco?.id) return;
    const kr = detalhe.key_results?.[0];
    const payload = {
      title: bloco.first_deliverable || bloco.name,
      description: bloco.description || '',
      paneldx_domain: detalhe.domain_key,
      origin_type: 'baseline',
      kanban_stage: 'Backlog',
      framework_block_id: bloco.id,
    };
    if (kr?.id) payload.linked_kr_id = kr.id;
    setCriando(true);
    setAviso('');
    try {
      const resposta = await createTdSprint(payload);
      const sprint = resposta.sprint || resposta;
      setAviso(`Desafio criado: ${sprint.title || payload.title}`);
      const painel = await getCockpit();
      setCockpit(painel.cockpit || painel);
    } catch (err) {
      setAviso(err.message || 'Não foi possível criar o desafio.');
    } finally {
      setCriando(false);
    }
  }

  function criarKr(bloco) {
    if (!detalhe) return;
    const params = new URLSearchParams({
      dimension: detalhe.dimension_key,
      domain: detalhe.domain_key,
    });
    if (bloco?.id) params.set('block', bloco.id);
    if (bloco?.first_deliverable) params.set('entrega', bloco.first_deliverable);
    navigate(`/strategic-planning?${params.toString()}`);
  }

  if (erro) {
    return <p className="p-6 text-sm text-red-700">{erro}</p>;
  }
  if (!cockpit) {
    return <p className="p-6 text-sm text-slate-500">Carregando o painel…</p>;
  }

  const bloco = detalhe?.blocks?.[0];

  return (
    <div className="space-y-6 pb-10">
      <header>
        <h2 className="font-display text-2xl font-semibold tracking-tight text-slate-900">
          {saudacao()}, {primeiroNome(userName)}
        </h2>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">{fraseDelta}</p>
      </header>

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Indicadores">
        {(cockpit.kpis || []).map((item) => (
          <article key={item.key} className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{item.label}</p>
            <p className="font-display mt-1 text-3xl font-semibold tracking-tight text-slate-900">
              {item.value == null ? '—' : numero(item.value, item.key === 'maturidade' ? 2 : item.key === 'ritmo' || item.key === 'desafios' ? 0 : 1)}
              {item.value != null && item.suffix ? <span className="ml-1 text-base font-medium text-slate-500">{item.suffix}</span> : null}
            </p>
            {item.hint && <p className="mt-2 text-xs text-slate-600">{item.hint}</p>}
            {item.value == null && !item.hint && <p className="mt-2 text-xs text-slate-500">Ainda sem série.</p>}
            <Spark series={item.series} />
          </article>
        ))}
      </section>

      <section id="jornada" className="grid gap-4 xl:grid-cols-2">
        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="font-display text-lg font-semibold tracking-tight">Jornada de maturidade</h3>
          <Jornada history={cockpit.maturity?.history} meta={cockpit.maturity?.next_round_target} />
          <p className="text-xs text-slate-500">
            {cockpit.maturity?.next_round_target == null
              ? 'A meta da próxima rodada aparece quando houver resultados-chave de maturidade.'
              : `A linha tracejada é a meta da próxima rodada: ${numero(cockpit.maturity.next_round_target)}.`}
          </p>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="font-display text-lg font-semibold tracking-tight">Nível e dimensões</h3>
          {(cockpit.levels?.items || []).length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">O framework ainda não descreve os níveis.</p>
          ) : (
            <ol className="mt-3 space-y-2">
              {cockpit.levels.items.map((nivel) => (
                <li key={nivel.level} className={nivel.current ? 'rounded-xl bg-teal-50 px-3 py-2' : 'px-3 py-1'}>
                  <p className="text-sm font-semibold text-slate-800">
                    {nivel.name}
                    {nivel.band ? <span className="ml-2 font-normal text-slate-500">{nivel.band}</span> : null}
                  </p>
                  {nivel.current && <p className="text-xs font-semibold text-teal-800">você está aqui</p>}
                  {nivel.description && <p className="text-xs text-slate-600">{nivel.description}</p>}
                </li>
              ))}
            </ol>
          )}
          <Radar dimensions={cockpit.dimensions} />
          <p className="text-center text-xs text-slate-500">
            Verde é o presente. Azul é a meta da dimensão.
            {(cockpit.dimensions || []).some((item) => item.sector?.kind === 'setor')
              ? ' Cinza tracejado é a mediana das escolas do setor.'
              : ''}
          </p>
          {(cockpit.dimensions || []).some((item) => item.sector?.kind !== 'setor' && item.sector?.label) && (
            <p className="mt-1 text-center text-xs text-slate-500">
              {(cockpit.dimensions || []).find((item) => item.sector?.label)?.sector.label}
            </p>
          )}
          <ul className="mt-2 space-y-1">
            {(cockpit.dimensions || []).map((item) => (
              <li key={item.key} className="flex items-center justify-between gap-3 text-sm">
                <span>
                  {item.name}{item.is_sector_dimension ? ' · setor' : ''}
                  {item.sector?.kind === 'setor' ? (
                    <span className="ml-2 text-xs text-slate-500">Escolas do setor ({item.sector.n})</span>
                  ) : item.sector?.formation ? (
                    <span className="ml-2 text-xs text-slate-500">{item.sector.formation}</span>
                  ) : null}
                </span>
                <span className="font-display tracking-tight">
                  {item.present == null ? '—' : numero(item.present, 2)}
                  {item.target != null ? ` → ${numero(item.target, 2)}` : ''}
                  {item.distance == null ? '' : ` ${item.distance > 0 ? '▲' : item.distance < 0 ? '▼' : '●'} ${numero(item.distance, 2)}`}
                </span>
              </li>
            ))}
          </ul>
        </article>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-display text-lg font-semibold tracking-tight">Matriz de maturidade</h3>
          <div className="flex gap-1 rounded-full bg-slate-100 p-1">
            {LEITURAS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setLeitura(item.id)}
                className={leitura === item.id ? 'rounded-full bg-white px-3 py-1 text-sm font-semibold' : 'px-3 py-1 text-sm text-slate-600'}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
        <p className="mt-2 text-xs text-slate-500">A urgência vem das perguntas de futuro, de 0 a 5. A prioridade junta o presente baixo com essa urgência.</p>
        {!matriz?.dimensions?.length || !matriz?.domains?.length ? (
          <p className="mt-4 text-sm text-slate-500">Ainda não há matriz neste framework.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-[720px] border-separate border-spacing-1 text-xs">
              <thead>
                <tr>
                  <th className="w-36" />
                  {matriz.domains.map((dominio) => (
                    <th key={dominio.key} className="px-1 text-center font-medium text-slate-500">{dominio.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {matriz.dimensions.map((dimensao) => (
                  <tr key={dimensao.key}>
                    <th className="pr-2 text-left font-medium text-slate-700">{dimensao.name}</th>
                    {matriz.domains.map((dominio) => {
                      const cell = (matriz.cells || []).find(
                        (item) => item.dimension_key === dimensao.key && item.domain_key === dominio.key,
                      );
                      const valor = valorDaLeitura(cell, leitura);
                      const ativa = celula?.dimension_key === dimensao.key && celula?.domain_key === dominio.key;
                      return (
                        <td key={dominio.key}>
                          <button
                            type="button"
                            onClick={() => setCelula({ dimension_key: dimensao.key, domain_key: dominio.key })}
                            className="relative flex h-12 w-full min-w-[4.5rem] items-center justify-center rounded-lg font-display tracking-tight"
                            style={{ background: corDaCelula(valor, leitura), outline: ativa ? '2px solid #0f766e' : 'none' }}
                          >
                            {valor == null ? '—' : numero(valor)}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {celula && (
          <div className="mt-4 rounded-2xl border border-slate-200 p-4">
            {detalheErro && <p className="text-sm text-red-700">{detalheErro}</p>}
            {!detalhe && !detalheErro && <p className="text-sm text-slate-500">Abrindo a célula…</p>}
            {detalhe && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-4 text-sm">
                  <p>Presente <strong className="font-display tracking-tight">{numero(detalhe.present)}</strong></p>
                  <p>Urgência <strong className="font-display tracking-tight">{numero(detalhe.urgency)}</strong> {detalhe.urgency_label || ''}</p>
                  <p>Meta da dimensão <strong className="font-display tracking-tight">{numero(detalhe.dimension_target)}</strong></p>
                </div>
                <SectorReference sector={detalhe.sector} />
                <div>
                  <h4 className="text-sm font-semibold">O que a {lugar} respondeu</h4>
                  {(detalhe.present_questions || []).length === 0 && (
                    <p className="mt-1 text-sm text-slate-500">Não há pergunta de presente nesta célula.</p>
                  )}
                  {(detalhe.present_questions || []).map((pergunta) => (
                    <div key={pergunta.id} className="mt-2">
                      <p className="text-sm text-slate-800">{pergunta.text}</p>
                      <ul className="mt-1 space-y-1">
                        {(pergunta.scale || []).map((opcao) => (
                          <li key={`${pergunta.id}-${opcao.value}`} className={opcao.selected ? 'rounded-lg bg-teal-50 px-2 py-1 text-sm' : 'px-2 py-1 text-sm text-slate-600'}>
                            <span className="font-medium">{opcao.label}</span>
                            {opcao.description ? <span className="ml-2 text-slate-500">{opcao.description}</span> : null}
                            {opcao.selected ? <span className="ml-2 text-xs font-semibold text-teal-800">marcada</span> : null}
                          </li>
                        ))}
                      </ul>
                      {!pergunta.scale?.length && pergunta.selected && (
                        <p className="text-sm">{pergunta.selected.label}</p>
                      )}
                    </div>
                  ))}
                  {(detalhe.future_questions || []).length > 0 && (
                    <p className="mt-2 text-sm text-slate-600">
                      Urgência declarada: {(detalhe.future_questions || []).map((item) => item.selected?.label || 'sem resposta').join(', ')}
                    </p>
                  )}
                </div>
                <div>
                  <h4 className="text-sm font-semibold">Bloco recomendado</h4>
                  {bloco ? (
                    <p className="mt-1 text-sm text-slate-700">
                      {bloco.name}
                      {bloco.description ? ` — ${bloco.description}` : ''}
                      {bloco.first_deliverable ? ` Primeira entrega: ${bloco.first_deliverable}.` : ''}
                    </p>
                  ) : (
                    <p className="mt-1 text-sm text-slate-500">Esta célula ainda não tem bloco no framework.</p>
                  )}
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <h4 className="text-sm font-semibold">Resultados-chave</h4>
                    {(detalhe.key_results || []).length === 0 && <p className="text-sm text-slate-500">Nenhum nesta célula.</p>}
                    <ul>{(detalhe.key_results || []).map((kr) => <li key={kr.id} className="text-sm">{kr.code} · {kr.description}</li>)}</ul>
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold">Desafios ligados</h4>
                    {(detalhe.challenges || []).length === 0 && <p className="text-sm text-slate-500">Nenhum ligado.</p>}
                    <ul>{(detalhe.challenges || []).map((item) => <li key={item.id} className="text-sm">{item.title} · {item.stage}</li>)}</ul>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={!bloco || criando}
                    onClick={() => transformar(bloco)}
                    className="rounded-full bg-teal-800 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
                  >
                    Transformar em desafio
                  </button>
                  <button
                    type="button"
                    onClick={() => criarKr(bloco)}
                    className="rounded-full border border-slate-300 px-4 py-2 text-sm font-semibold"
                  >
                    Criar KR desta célula
                  </button>
                </div>
                {aviso && <p className="text-sm text-slate-700" data-sprint-note="1">{aviso}</p>}
              </div>
            )}
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-4">
        <h3 className="font-display text-lg font-semibold tracking-tight">Desafios em andamento</h3>
        {origens.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">Nenhum desafio em andamento.</p>
        ) : (
          <>
            <div className="mt-3 flex gap-2">
              {origens.map((nome) => (
                <button key={nome} type="button" onClick={() => setOrigem(nome)} className={origemAtiva === nome ? 'rounded-full bg-slate-900 px-3 py-1 text-sm text-white' : 'rounded-full bg-slate-100 px-3 py-1 text-sm'}>
                  {nome}
                </button>
              ))}
            </div>
            <ul className="mt-4 space-y-3">
              {desafios.map((item) => (
                <li key={item.id || item.title} className="flex items-center gap-3 rounded-xl border border-slate-100 px-3 py-2">
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold">
                    {(item.owner_name || '?').slice(0, 2).toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">{item.title}</p>
                    <p className="text-xs text-slate-500">{nomeDoDominio(cockpit, item.domain)} · {item.suggestion || item.stage} · {item.owner_name || 'sem dono'}</p>
                    <p className="text-xs text-slate-600">{item.kr_code ? `${item.kr_code} · ` : ''}{item.kr || 'sem resultado-chave'}</p>
                  </div>
                  <div className="text-center">
                    <Anel pct={item.progress_pct} />
                    <p className="font-display text-xs tracking-tight">{item.progress_pct == null ? '—' : `${numero(item.progress_pct, 0)}%`}</p>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-4">
        <h3 className="font-display text-lg font-semibold tracking-tight">{escola ? 'Time da transformação' : 'Equipe e alocação'}</h3>
        {!equipe || equipe.total === 0 ? (
          <p className="mt-3 text-sm text-slate-500">Nenhuma pessoa ativa na equipe.</p>
        ) : (
          <>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Pessoas', equipe.total],
                ['Alocadas', equipe.allocated],
                ['Sobrecarregadas', equipe.overloaded],
                ['Livres', equipe.free],
              ].map(([rotulo, valor]) => (
                <p key={rotulo} className="text-sm text-slate-500">{rotulo}<span className="font-display mt-1 block text-2xl font-semibold tracking-tight text-slate-900">{valor}</span></p>
              ))}
            </div>
            <ul className="mt-4 space-y-2">
              {equipe.roles.map((papel) => (
                <li key={papel.role}>
                  <button type="button" onClick={() => setFuncao(papel.role)} className="w-full text-left">
                    <span className="flex justify-between text-sm"><span>{papel.role}</span><span>{papel.allocated}/{papel.total}</span></span>
                    <span className="mt-1 block h-2 overflow-hidden rounded-full bg-slate-100">
                      <span className="block h-full bg-teal-700" style={{ width: `${papel.total ? (papel.allocated / papel.total) * 100 : 0}%` }} />
                      {papel.overloaded > 0 && (
                        <span className="-mt-2 block h-full bg-orange-500" style={{ width: `${(papel.overloaded / papel.total) * 100}%` }} />
                      )}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {funcaoAberta && (
              <ul className="mt-4 space-y-2">
                {funcaoAberta.people.map((pessoa) => (
                  <li key={pessoa.id} className="rounded-xl bg-slate-50 px-3 py-2 text-sm">
                    <span className="font-semibold">{pessoa.name}</span>
                    <span className="ml-2 text-slate-600">{pessoa.status}</span>
                    {pessoa.challenges?.length > 0 && (
                      <p className="text-xs text-slate-500">{pessoa.challenges.map((item) => item.title).join(', ')}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </section>

      <section className="grid gap-3 lg:grid-cols-3">
        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-semibold">Aulas dadas</h3>
          {cockpit.gemba?.inove_last_sync_at && (
            <p className="mt-1 text-xs text-slate-500">
              Última atualização do inove4us:{' '}
              {new Date(cockpit.gemba.inove_last_sync_at).toLocaleString('pt-BR')}
            </p>
          )}
          {!(cockpit.gemba?.ppc_weekly || []).some((semana) => semana.pct != null) ? (
            <p className="mt-2 text-sm text-slate-500">Nenhuma aula registrada nas últimas semanas.</p>
          ) : (
            <ul className="mt-2 space-y-1 text-sm">
              {cockpit.gemba.ppc_weekly.map((semana) => (
                <li key={semana.week} className="flex justify-between">
                  <span>{semana.week}</span>
                  <span className="font-display tracking-tight">{semana.pct == null ? '—' : `${numero(semana.pct, 0)}%`}</span>
                </li>
              ))}
            </ul>
          )}
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-semibold">Funil Kaizen</h3>
          {(cockpit.gemba?.funnel || []).length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">Sem tickets.</p>
          ) : (
            <ul className="mt-2 space-y-1 text-sm">
              {cockpit.gemba.funnel.map((etapa) => (
                <li key={etapa.stage} className="flex justify-between"><span>{etapa.label}</span><span className="font-display tracking-tight">{etapa.count}</span></li>
              ))}
            </ul>
          )}
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-semibold">Turmas × 7 dias</h3>
          {(cockpit.gemba?.heatmap?.rows || []).length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">Sem turmas no mapa.</p>
          ) : (
            <div className="mt-2 overflow-x-auto">
              <table className="text-xs">
                <tbody>
                  {cockpit.gemba.heatmap.rows.map((linha) => (
                    <tr key={linha.id}>
                      <th className="pr-2 text-left font-medium">{linha.name}</th>
                      {linha.counts.map((contagem, index) => (
                        <td key={cockpit.gemba.heatmap.days[index]} className="px-1">
                          <span className="inline-block h-4 w-4 rounded" style={{ background: contagem ? `rgba(234, 88, 12, ${Math.min(1, 0.25 + contagem * 0.2)})` : '#f1f5f9' }} title={String(contagem)} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>
      </section>
    </div>
  );
}
