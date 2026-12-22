import { useEffect, useState, type FormEvent } from "react";
import { carregarPlanos, criarPadaria, textoDoErro, type Organizacao, type PlanoCatalogo, type SessaoInfo } from "../lib/api";
import { registrarEvento } from "../lib/rastreio";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { Marca } from "../shell/Marca";
import "../shell/tokens.css";
import "./pages.css";

/** Quem entrou mas não opera nenhuma organização (como o admin da plataforma). */
export function SemOrganizacao({ sessao, onSair }: { sessao: SessaoInfo; onSair: () => void }) {
  return (
    <div className="gestao-frame gestao-login-frame">
      <main className="gestao-login">
        <p className="gestao-login-brand">
          <Marca altura={96} />
        </p>
        <Card className="gestao-login-card">
          <div className="gestao-login-corpo">
            <h1>Sua conta não opera nenhuma organização</h1>
            <p className="gestao-login-help">
              Você entrou como <strong>{sessao.nome}</strong>
              {sessao.admin_plataforma ? ", administrador da plataforma" : ""}. Esta conta não lança, ajusta nem junta nada:
              quem opera um estabelecimento é membro dele. Peça a quem administra para vincular você a uma organização.
            </p>
            <Button className="gestao-login-submit" onClick={onSair}>
              Sair
            </Button>
          </div>
        </Card>
      </main>
    </div>
  );
}

/** Quem tem mais de uma organização escolhe em qual vai trabalhar. */
export function EscolherOrganizacao({
  sessao,
  onEscolher,
  onSair,
  erro,
}: {
  sessao: SessaoInfo;
  onEscolher: (org: Organizacao) => void;
  onSair: () => void;
  erro: string | null;
}) {
  return (
    <div className="gestao-frame gestao-login-frame">
      <main className="gestao-login">
        <p className="gestao-login-brand">
          <Marca altura={96} />
        </p>
        <Card className="gestao-login-card">
          <div className="gestao-login-corpo">
            <h1>Em qual organização você vai trabalhar?</h1>
            <p className="gestao-login-help">Olá, {sessao.nome}. Você pode trocar depois, pelo menu da sua conta.</p>
            <ul className="gestao-org-lista" aria-label="Suas organizações">
              {sessao.organizacoes.map((org) => (
                <li key={org.id}>
                  <button type="button" className="gestao-org-opcao" onClick={() => onEscolher(org)}>
                    <strong>{org.nome}</strong>
                    {org.cnpj_formatado ? <span>CNPJ {org.cnpj_formatado}</span> : null}
                  </button>
                </li>
              ))}
            </ul>
            {erro ? (
              <p role="alert" className="gestao-login-erro">
                {erro}
              </p>
            ) : null}
            <Button className="gestao-login-submit" onClick={onSair}>
              Sair
            </Button>
          </div>
        </Card>
      </main>
    </div>
  );
}

/**
 * GESTAO-030 — quem entrou por código pela primeira vez: só o nome da padaria (e o da pessoa).
 * A padaria nasce no plano Gratuito; os dados completos ficam para a hora de assinar.
 */
export function PrimeiraPadaria({
  sessao,
  onCriada,
  onSair,
}: {
  sessao: SessaoInfo;
  onCriada: (sessao: SessaoInfo) => void;
  onSair: () => void;
}) {
  const sugestaoNome = sessao.nome && !sessao.nome.includes("@") ? sessao.nome : "";
  const [nomePessoa, setNomePessoa] = useState(sugestaoNome);
  const [padaria, setPadaria] = useState("");
  // RECIPO-10: o tipo de negócio vem primeiro, sem valor marcado, porque decide os padrões com que a conta nasce.
  const [segmento, setSegmento] = useState<"padaria" | "restaurante" | "">("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const pronto = segmento !== "" && nomePessoa.trim().length >= 2 && padaria.trim().length >= 2;
  // GESTAO-036: os limites do Gratuito vêm do catálogo do Hub (o criador de planos).
  const [gratuito, setGratuito] = useState<PlanoCatalogo | null>(null);
  useEffect(() => {
    let vivo = true;
    carregarPlanos()
      .then((lista) => vivo && setGratuito(lista.find((p) => p.id === "gratuito") ?? null))
      .catch(() => undefined);
    return () => {
      vivo = false;
    };
  }, []);
  const limitesGratuito = gratuito
    ? `${gratuito.receitas === null ? "receitas sem limite" : `até ${gratuito.receitas} receitas`} e ${
        gratuito.usuarios === null ? "usuários sem limite" : gratuito.usuarios === 1 ? "1 usuário" : `até ${gratuito.usuarios} usuários`
      }, sem prazo`
    : "sem prazo e sem cobrança";

  async function criar(event: FormEvent) {
    event.preventDefault();
    if (!pronto || enviando) return;
    setEnviando(true);
    setErro(null);
    try {
      const nova = await criarPadaria(padaria.trim(), nomePessoa.trim(), segmento || "padaria");
      registrarEvento("cadastro_concluir", { plano: "gratuito" });
      onCriada(nova);
    } catch (falha) {
      setErro(textoDoErro(falha, "Não foi possível criar o estabelecimento agora. Tente de novo em instantes."));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="gestao-frame gestao-login-frame">
      <main className="gestao-login">
        <p className="gestao-login-brand">
          <Marca altura={96} />
        </p>
        <Card className="gestao-login-card">
          <form onSubmit={criar} noValidate>
            <h1>Bem-vindo ao Recipo</h1>
            <p className="gestao-login-help">Falta só dizer o tipo do seu negócio, quem você é e como ele se chama.</p>
            <fieldset className="painel-opcoes">
              <legend>Tipo de negócio</legend>
              <label>
                <input type="radio" name="segmento" checked={segmento === "restaurante"} onChange={() => setSegmento("restaurante")} />
                <span>Restaurante, bar ou cozinha de produção</span>
              </label>
              <label>
                <input type="radio" name="segmento" checked={segmento === "padaria"} onChange={() => setSegmento("padaria")} />
                <span>Padaria ou confeitaria</span>
              </label>
            </fieldset>
            <label className="gestao-field">
              <span>Seu nome</span>
              <input
                name="nome_pessoa"
                type="text"
                autoComplete="name"
                value={nomePessoa}
                onChange={(event) => setNomePessoa(event.target.value)}
                maxLength={120}
                required
              />
            </label>
            <label className="gestao-field">
              <span>Nome do estabelecimento</span>
              <input
                name="padaria"
                type="text"
                autoComplete="organization"
                value={padaria}
                onChange={(event) => setPadaria(event.target.value)}
                maxLength={160}
                aria-describedby="padaria-ajuda"
                required
              />
            </label>
            <p id="padaria-ajuda" className="gestao-login-plano">
              Você começa no plano <strong>Gratuito</strong>: {limitesGratuito}. CNPJ e endereço só são pedidos se você
              assinar.
            </p>
            {erro ? (
              <p role="alert" className="gestao-login-erro">
                {erro}
              </p>
            ) : null}
            <Button type="submit" variant="primary" className="gestao-login-submit" disabled={!pronto || enviando}>
              {enviando ? "Criando…" : "Começar"}
            </Button>
            <button type="button" className="gestao-link gestao-login-sair" onClick={onSair}>
              Sair
            </button>
          </form>
        </Card>
      </main>
    </div>
  );
}
