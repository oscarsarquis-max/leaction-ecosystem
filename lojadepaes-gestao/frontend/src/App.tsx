import { useCallback, useEffect, useMemo, useState } from "react";
import { registrarEvento, telaDoEndereco } from "./lib/rastreio";
import { podeSair } from "./lib/guardaSaida";
import { GestaoContext, type GestaoCtx } from "./contexto";
import {
  aoAtingirLimite,
  aoPerderSessao,
  carregarAssinatura,
  carregarFuncoes,
  carregarFluxo,
  carregarSessao,
  escolherOrganizacao,
  sair,
  textoDoErro,
  type Assinatura,
  type Etapa,
  type SessaoInfo,
} from "./lib/api";
import { EscolherOrganizacao, PrimeiraPadaria, SemOrganizacao } from "./pages/Conta";
import { Plano } from "./pages/Plano";
import { Button } from "./shell/Button";
import { Modal } from "./shell/Modal";
import { EntradaSemNota } from "./pages/EntradaSemNota";
import { Entradas } from "./pages/Entradas";
import { Hoje } from "./pages/Hoje";
import { Comanda } from "./pages/Comanda";
import { Producao } from "./pages/Producao";
import { Programacoes } from "./pages/Programacoes";
import { Ingredientes } from "./pages/Ingredientes";
import { Produtos } from "./pages/Produtos";
import { EditorReceita, Receitas } from "./pages/Receitas";
import { Locais } from "./pages/Locais";
import { Padroes } from "./pages/Padroes";
import { Custos } from "./pages/Custos";
import { FichaImpressao, FichaProduto, Fichas } from "./pages/Ficha";
import { Itens } from "./pages/Itens";
import { Clientes, Fornecedores } from "./pages/Cadastros";
import { Catalogo, ProdutoPagina } from "./pages/Catalogo";
import { Parceiros } from "./pages/Parceiros";
import { Vendas } from "./pages/Vendas";
import { Login } from "./pages/Login";
import { Usuarios } from "./pages/Usuarios";
import { AbrirModelo } from "./relatorios/AbrirModelo";
import { EditorModelo } from "./relatorios/EditorModelo";
import { ListaRelatorios } from "./relatorios/ListaRelatorios";
import { RelatoriosPage } from "./relatorios/RelatoriosPage";
import { Shell } from "./shell/Shell";

type Estado =
  | { fase: "carregando" }
  | { fase: "anonimo" }
  | { fase: "logado"; sessao: SessaoInfo }
  | { fase: "erro" };

const ROTAS = ["/", "/entradas", "/entradas/nova", "/entradas/sem-nota", "/ingredientes", "/produtos", "/receitas", "/producao", "/producao/dia", "/producao/programacoes", "/producao/comanda", "/gestao/custos", "/gestao/padroes", "/gestao/locais", "/gestao/usuarios", "/gestao/plano", "/relatorios", "/relatorios/resumo", "/relatorios/novo"];

/** Telas só do dono (a permissão que o servidor dá só a ele). */
const SO_DONO = ["/gestao/usuarios", "/gestao/plano"];

/** RECIPO-09: relatório personalizado (abrir e editar). */
const ROTA_MODELO = /^\/relatorios\/[0-9a-f-]{36}(?:\/editar)?$/;

/** FICHA: telas da ficha técnica (só com a função "ficha_tecnica" ligada na padaria). */
const ROTA_FICHA = /^\/ficha(?:\/imprimir|\/[^/]+)?$/;
/** FICHA-05: telas do menu novo (só com a função "menu_novo"). */
const ROTAS_MENU_NOVO = ["/itens", "/unidades", "/clientes", "/fornecedores", "/parceiros", "/vendas", "/financeiro/margens", "/financeiro/regras"];
/** RECIPO-12: a página do produto (abas Ingredientes, Receita e Ficha técnica), só no menu novo. */
const ROTA_PRODUTO = /^\/produtos\/[^/]+$/;

function enderecoAtual(): { path: string; search: string } {
  return { path: window.location.pathname || "/", search: window.location.search || "" };
}

export function App() {
  const [estado, setEstado] = useState<Estado>({ fase: "carregando" });
  const [local, setLocal] = useState(enderecoAtual);
  const [etapas, setEtapas] = useState<Etapa[] | null>(null);
  const [erroOrg, setErroOrg] = useState<string | null>(null);
  const [tituloPagina, setTituloPagina] = useState<string | null>(null);
  const definirTitulo = useCallback((titulo: string | null) => setTituloPagina(titulo), []);
  const [assinatura, setAssinatura] = useState<Assinatura | null>(null);
  const [limite, setLimite] = useState<string | null>(null);
  /** null = ainda carregando; [] = nenhuma função nova (o Recipes de sempre). */
  const [funcoes, setFuncoes] = useState<string[] | null>(null);

  const navegar = useCallback((para: string, substituir = false) => {
    const alvo = new URL(para, window.location.origin);
    const completo = `${alvo.pathname}${alvo.search}`;
    if (completo !== `${window.location.pathname}${window.location.search}`) {
      if (!podeSair()) return;
      if (substituir) window.history.replaceState(null, "", completo);
      else window.history.pushState(null, "", completo);
    }
    setLocal({ path: alvo.pathname, search: alvo.search });
    window.scrollTo?.(0, 0);
  }, []);

  useEffect(() => {
    const aoVoltar = () => {
      if (!podeSair()) {
        window.history.pushState(null, "", `${local.path}${local.search}`);
        return;
      }
      setLocal(enderecoAtual());
    };
    window.addEventListener("popstate", aoVoltar);
    return () => window.removeEventListener("popstate", aoVoltar);
  }, [local]);

  useEffect(() => {
    aoPerderSessao(() => setEstado({ fase: "anonimo" }));
    aoAtingirLimite((mensagem) => setLimite(mensagem || "Você chegou ao limite do seu plano."));
    return () => {
      aoPerderSessao(null);
      aoAtingirLimite(null);
    };
  }, []);

  useEffect(() => {
    let ativo = true;
    carregarSessao()
      .then((sessao) => {
        if (ativo) setEstado(sessao ? { fase: "logado", sessao } : { fase: "anonimo" });
      })
      .catch(() => {
        if (ativo) setEstado({ fase: "erro" });
      });
    return () => {
      ativo = false;
    };
  }, []);

  const sessao = estado.fase === "logado" ? estado.sessao : null;
  const operando = Boolean(sessao?.organizacao) && !sessao?.precisa_escolher_organizacao;
  const organizacaoId = sessao?.organizacao?.id ?? null;
  const ehDono = Boolean(sessao?.permissoes.includes("gerenciar_usuarios"));

  const atualizarAssinatura = useCallback(() => {
    carregarAssinatura()
      .then(setAssinatura)
      .catch(() => setAssinatura(null));
  }, []);

  // Só o dono vê o plano (o "Assinar" no topo e a tela Plano).
  useEffect(() => {
    if (operando && ehDono) atualizarAssinatura();
    else setAssinatura(null);
  }, [operando, ehDono, organizacaoId, atualizarAssinatura]);

  const atualizarFluxo = useCallback(() => {
    carregarFluxo()
      .then((fluxo) => setEtapas(fluxo.etapas))
      .catch(() => {
        // as bolinhas ficam como estavam; a tela em si mostra o erro se for o caso
      });
  }, []);

  useEffect(() => {
    if (operando) atualizarFluxo();
    else setEtapas(null);
  }, [operando, organizacaoId, atualizarFluxo]);

  useEffect(() => {
    let ativo = true;
    setFuncoes(null);
    if (!operando) return;
    carregarFuncoes()
      .then((lista) => {
        if (ativo) setFuncoes(lista);
      })
      .catch(() => {
        if (ativo) setFuncoes([]);
      });
    return () => {
      ativo = false;
    };
  }, [operando, organizacaoId]);
  const temFicha = Boolean(funcoes?.includes("ficha_tecnica"));
  const temMenuNovo = Boolean(funcoes?.includes("menu_novo"));

  // Endereço que não existe volta para Hoje; quem não pode ver Usuários também.
  useEffect(() => {
    if (!operando || !sessao) return;
    const ficha = ROTA_FICHA.test(local.path);
    const novo = ROTAS_MENU_NOVO.includes(local.path) || ROTA_PRODUTO.test(local.path);
    if ((ficha || novo) && funcoes === null) return; // espera saber se a função está ligada
    const conhecida =
      ROTAS.includes(local.path) || ROTA_MODELO.test(local.path) || /^\/receitas\/[^/]+$/.test(local.path) || (ficha && temFicha) || (novo && temMenuNovo);
    const permitida = !SO_DONO.includes(local.path) || sessao.permissoes.includes("gerenciar_usuarios");
    if (!conhecida || !permitida) navegar("/", true);
  }, [operando, sessao, local.path, navegar, funcoes, temFicha, temMenuNovo]);

  async function aoSair() {
    try {
      await sair();
    } catch {
      // sem sessão no servidor: o resultado para quem usa é o mesmo
    }
    setEstado({ fase: "anonimo" });
    setEtapas(null);
    navegar("/entrar", true);
  }

  async function trocarOrganizacao(id: string) {
    setErroOrg(null);
    try {
      const nova = await escolherOrganizacao(id);
      setEstado({ fase: "logado", sessao: nova });
      navegar("/", true);
    } catch (falha) {
      setErroOrg(textoDoErro(falha, "Não foi possível trocar de organização agora."));
    }
  }

  // SPG1: uma marca por tela visitada, só com a padaria aberta (sem dados dela).
  const organizacaoAberta = estado.fase === "logado" && Boolean(estado.sessao.organizacao);
  useEffect(() => {
    if (organizacaoAberta) {
      registrarEvento(`tela_${telaDoEndereco(local.path)}`);
    }
  }, [organizacaoAberta, local.path]);

  const contexto: GestaoCtx | null = useMemo(
    () =>
      sessao
        ? {
            sessao,
            search: local.search,
            navegar,
            atualizarFluxo,
            pode: (acao: string) => sessao.permissoes.includes(acao),
            definirTitulo,
            tituloPagina,
            assinatura,
            atualizarAssinatura,
            funcoes: funcoes ?? [],
          }
        : null,
    [sessao, local.search, navegar, atualizarFluxo, definirTitulo, tituloPagina, assinatura, atualizarAssinatura, funcoes],
  );

  if (estado.fase === "carregando") {
    return (
      <div className="gestao-frame" role="status" aria-live="polite">
        <p style={{ padding: 24, margin: 0 }}>Carregando…</p>
      </div>
    );
  }

  if (estado.fase === "erro") {
    return (
      <div className="gestao-frame">
        <p role="alert" style={{ padding: 24, margin: 0 }}>
          Não consegui falar com o servidor. Recarregue a página em instantes.
        </p>
      </div>
    );
  }

  if (estado.fase === "anonimo") {
    return (
      <Login
        onEntrou={(nova) => {
          setEstado({ fase: "logado", sessao: nova });
          navegar("/", true);
        }}
      />
    );
  }

  if (estado.sessao.precisa_escolher_organizacao) {
    return (
      <EscolherOrganizacao
        sessao={estado.sessao}
        erro={erroOrg}
        onEscolher={(org) => void trocarOrganizacao(org.id)}
        onSair={() => void aoSair()}
      />
    );
  }

  const semPadaria =
    !estado.sessao.admin_plataforma && (estado.sessao.precisa_padaria || estado.sessao.organizacoes.length === 0);
  if (semPadaria) {
    return (
      <PrimeiraPadaria
        sessao={estado.sessao}
        onCriada={(nova) => {
          setEstado({ fase: "logado", sessao: nova });
          navegar("/", true);
        }}
        onSair={() => void aoSair()}
      />
    );
  }

  if (!estado.sessao.organizacao || !contexto) {
    return <SemOrganizacao sessao={estado.sessao} onSair={() => void aoSair()} />;
  }

  if (local.path === "/producao/comanda") {
    return (
      <GestaoContext.Provider value={contexto}>
        <Comanda />
      </GestaoContext.Provider>
    );
  }

  if (local.path === "/ficha/imprimir" && temFicha) {
    return (
      <GestaoContext.Provider value={contexto}>
        <FichaImpressao />
      </GestaoContext.Provider>
    );
  }

  let pagina;
  switch (local.path) {
    case "/ficha":
      pagina = temFicha ? <Fichas /> : <Hoje />;
      break;
    case "/itens":
      pagina = temMenuNovo ? <Itens key="itens" /> : <Hoje />;
      break;
    case "/unidades":
      pagina = temMenuNovo ? <Itens key="unidades" soIngredientes /> : <Hoje />;
      break;
    case "/clientes":
      pagina = temMenuNovo ? <Clientes /> : <Hoje />;
      break;
    case "/fornecedores":
      pagina = temMenuNovo ? <Fornecedores /> : <Hoje />;
      break;
    case "/parceiros":
      pagina = temMenuNovo ? <Parceiros /> : <Hoje />;
      break;
    case "/vendas":
      pagina = temMenuNovo ? <Vendas /> : <Hoje />;
      break;
    case "/financeiro/margens":
      pagina = temMenuNovo ? <Custos key="margens" parte="margens" /> : <Hoje />;
      break;
    case "/financeiro/regras":
      pagina = temMenuNovo ? <Custos key="regras" parte="regras" /> : <Hoje />;
      break;
    case "/entradas":
      // Entrada é só manual: links antigos com ?nova=1 abrem direto a nova entrada.
      pagina = new URLSearchParams(local.search).get("nova") ? <EntradaSemNota /> : <Entradas />;
      break;
    case "/entradas/nova":
    case "/entradas/sem-nota":
      pagina = <EntradaSemNota />;
      break;
    case "/ingredientes":
      pagina = <Ingredientes />;
      break;
    case "/produtos":
      pagina = temMenuNovo ? <Catalogo /> : <Produtos />;
      break;
    case "/receitas":
      pagina = <Receitas />;
      break;
    case "/producao":
    case "/producao/dia":
      pagina = <Producao dia={local.path === "/producao/dia"} />;
      break;
    case "/producao/programacoes":
      pagina = <Programacoes />;
      break;
    case "/relatorios":
      pagina = <ListaRelatorios />;
      break;
    case "/relatorios/resumo":
      pagina = <RelatoriosPage />;
      break;
    case "/relatorios/novo":
      pagina = <EditorModelo key="novo" />;
      break;
    case "/gestao/custos":
      pagina = <Custos />;
      break;
    case "/gestao/padroes":
      pagina = <Padroes />;
      break;
    case "/gestao/locais":
      pagina = <Locais />;
      break;
    case "/gestao/usuarios":
      pagina = <Usuarios />;
      break;
    case "/gestao/plano":
      pagina = <Plano />;
      break;
    default:
      pagina = ROTA_PRODUTO.test(local.path) && temMenuNovo ? (
        <ProdutoPagina key={local.path} produtoId={decodeURIComponent(local.path.slice("/produtos/".length))} />
      ) : local.path.startsWith("/receitas/") && temMenuNovo ? (
        <ProdutoPagina key={local.path} produtoId={decodeURIComponent(local.path.slice("/receitas/".length))} abaFixa="receita" />
      ) : local.path.startsWith("/receitas/") ? (
        <EditorReceita produtoId={decodeURIComponent(local.path.slice("/receitas/".length))} />
      ) : ROTA_MODELO.test(local.path) ? (
        local.path.endsWith("/editar") ? (
          <EditorModelo key={local.path} id={local.path.split("/")[2]} />
        ) : (
          <AbrirModelo key={local.path} id={local.path.split("/")[2]} />
        )
      ) : local.path.startsWith("/ficha/") && temFicha && temMenuNovo ? (
        <ProdutoPagina key={local.path} produtoId={decodeURIComponent(local.path.slice("/ficha/".length))} abaFixa="ficha" />
      ) : local.path.startsWith("/ficha/") && temFicha ? (
        <FichaProduto produtoId={decodeURIComponent(local.path.slice("/ficha/".length))} />
      ) : (
        <Hoje />
      );
  }

  return (
    <GestaoContext.Provider value={contexto}>
      <Shell
        path={local.path}
        onNavigate={navegar}
        sessao={estado.sessao}
        etapas={etapas}
        onSair={() => void aoSair()}
        onTrocarOrganizacao={(id) => void trocarOrganizacao(id)}
      >
        {pagina}
      </Shell>
      {limite ? (
        <Modal
          titulo="Limite do plano"
          onFechar={() => setLimite(null)}
          rodape={
            <>
              <Button onClick={() => setLimite(null)}>Agora não</Button>
              {ehDono ? (
                <Button
                  variant="primary"
                  onClick={() => {
                    setLimite(null);
                    navegar("/gestao/plano");
                  }}
                >
                  Ver planos
                </Button>
              ) : null}
            </>
          }
        >
          <p className="plano-limite-texto">{limite}</p>
          <p className="plano-limite-texto">
            {ehDono
              ? "O que já existe continua funcionando. Para criar mais, mude de plano."
              : "O que já existe continua funcionando. Para criar mais, fale com o dono do estabelecimento."}
          </p>
        </Modal>
      ) : null}
    </GestaoContext.Provider>
  );
}
