import { useContext, useEffect, useState, type RefObject } from "react";
import { GestaoContext } from "../contexto";
import type { Etapa, SessaoInfo } from "../lib/api";
import { PAPEIS } from "../lib/format";
import { Button } from "./Button";
import { Marca } from "./Marca";
import { Ponto } from "./Ponto";
import { ETAPAS_BASE, GESTAO_ITENS, MENU_NOVO, activeMenuNovo, activeNavId, type GrupoMenu } from "./nav";

type Props = {
  path: string;
  open: boolean;
  narrow?: boolean;
  etapas: Etapa[] | null;
  sessao: SessaoInfo;
  onNavigate: (href: string) => void;
  onClose?: () => void;
  onSair: () => void;
  onTrocarOrganizacao: (id: string) => void;
  sidebarRef: RefObject<HTMLElement>;
};

function CloseIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" focusable="false">
      <path d="M5 5l10 10M15 5 5 15" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function Sidebar({
  path,
  open,
  narrow = false,
  etapas,
  sessao,
  onNavigate,
  onClose,
  onSair,
  onTrocarOrganizacao,
  sidebarRef,
}: Props) {
  const active = activeNavId(path);
  const lista = etapas ?? ETAPAS_BASE;
  const permissoes = sessao.permissoes;
  const funcoes = useContext(GestaoContext)?.funcoes ?? [];
  const menuNovo = funcoes.includes("menu_novo");
  const brand = (
    <a
      className="gestao-brand-link"
      href="/"
      aria-label="Recipo: ir para Hoje"
      onClick={(event) => {
        event.preventDefault();
        onNavigate("/");
      }}
    >
      <Marca altura={64} />
    </a>
  );
  return (
    <aside id="gestao-menu" className={open ? "gestao-side is-open" : "gestao-side"} ref={sidebarRef} hidden={!open}>
      {narrow ? (
        <div className="gestao-drawer-head">
          {brand}
          <button type="button" className="gestao-drawer-close" aria-label="Fechar menu" onClick={onClose}>
            <CloseIcon />
          </button>
        </div>
      ) : (
        brand
      )}
      {menuNovo ? (
        <MenuNovo path={path} etapas={lista} permissoes={permissoes} funcoes={funcoes} onNavigate={onNavigate} />
      ) : (
      <nav className="gestao-side-nav" aria-label="Menu da Gestão">
          <div className="gestao-side-group">
            <a
              className={active === "hoje" ? "nl on" : "nl"}
              href="/"
              aria-current={active === "hoje" ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                onNavigate("/");
              }}
            >
              <span className="nl-nome">Hoje</span>
            </a>
          </div>
  
          <div className="gestao-side-group">
            <p className="ng">Fluxo da cozinha</p>
            {lista.map((etapa, indice) => {
              const conteudo = (
                <>
                  <span className="etapa-num" aria-hidden="true">
                    {indice + 1}
                  </span>
                  <span className="etapa-txt">
                    <span className="etapa-linha">
                      <span className="etapa-nome">{etapa.nome}</span>
                      {etapa.href ? null : <span className="soon">em breve</span>}
                    </span>
                    <span className="etapa-frase">{etapa.href ? etapa.frase || etapa.pergunta : etapa.pergunta}</span>
                  </span>
                  <Ponto estado={etapa.estado} />
                </>
              );
              return etapa.href ? (
                <a
                  key={etapa.id}
                  className={active === etapa.id ? "nl etapa on" : "nl etapa"}
                  href={etapa.href}
                  aria-current={active === etapa.id ? "page" : undefined}
                  onClick={(event) => {
                    event.preventDefault();
                    onNavigate(etapa.href!);
                  }}
                >
                  {conteudo}
                </a>
              ) : (
                <span key={etapa.id} className="nl etapa off" aria-disabled="true">
                  {conteudo}
                </span>
              );
            })}
          </div>
  
          <div className="gestao-side-group">
            <p className="ng">Gestão</p>
            {GESTAO_ITENS.filter(
              (i) => (!i.permissao || permissoes.includes(i.permissao)) && (!i.funcao || funcoes.includes(i.funcao)),
            ).map((item) =>
              item.href ? (
                <a
                  key={item.id}
                  className={active === item.id ? "nl on" : "nl"}
                  href={item.href}
                  aria-current={active === item.id ? "page" : undefined}
                  onClick={(event) => {
                    event.preventDefault();
                    onNavigate(item.href!);
                  }}
                >
                  <span className="nl-nome">{item.label}</span>
                </a>
              ) : (
                <span key={item.id} className="nl off" aria-disabled="true">
                  <span className="nl-nome">{item.label}</span>
                  <span className="soon">em breve</span>
                </span>
              ),
            )}
          </div>
        </nav>
      )}

      {narrow ? (
        <div className="gestao-side-foot">
          <p className="foot-pessoa">
            <strong>{sessao.nome}</strong>
            <span>{sessao.papel ? (PAPEIS[sessao.papel] ?? sessao.papel) : "Admin da plataforma"}</span>
          </p>
          {sessao.organizacoes.length > 1 ? (
            <div className="foot-orgs" role="group" aria-label="Trocar de organização">
              <p className="ng">Organização</p>
              {sessao.organizacoes.map((org) => (
                <button
                  key={org.id}
                  type="button"
                  className={org.id === sessao.organizacao?.id ? "nl on" : "nl"}
                  aria-pressed={org.id === sessao.organizacao?.id}
                  onClick={() => onTrocarOrganizacao(org.id)}
                >
                  <span className="nl-nome">{org.nome}</span>
                </button>
              ))}
            </div>
          ) : null}
          <Button className="foot-sair" onClick={onSair}>
            Sair
          </Button>
        </div>
      ) : null}
    </aside>
  );
}

// ---------------------------------------------------------------- RECIPO-12: menu novo

const PESO: Record<string, number> = { falta: 2, atencao: 1 };

function Icone({ d }: { d: string }) {
  return (
    <svg className="nm-icone" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Seta({ aberto }: { aberto: boolean }) {
  return (
    <svg className={aberto ? "nm-seta aberta" : "nm-seta"} width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M6 4l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function MenuNovo({
  path,
  etapas,
  permissoes,
  funcoes,
  onNavigate,
}: {
  path: string;
  etapas: Etapa[];
  permissoes: string[];
  funcoes: string[];
  onNavigate: (href: string) => void;
}) {
  const ativo = activeMenuNovo(path);
  const grupos: GrupoMenu[] = MENU_NOVO.map((g) => ({
    ...g,
    itens: g.itens.filter((i) => (!i.permissao || permissoes.includes(i.permissao)) && (!i.funcao || funcoes.includes(i.funcao))),
  })).filter((g) => g.href || g.itens.length > 0);
  const doAtivo = grupos.find((g) => g.itens.some((i) => i.id === ativo))?.id ?? null;
  const [abertos, setAbertos] = useState<Record<string, boolean>>(() => (doAtivo ? { [doAtivo]: true } : {}));
  useEffect(() => {
    if (doAtivo) setAbertos((atual) => (atual[doAtivo] ? atual : { ...atual, [doAtivo]: true }));
  }, [doAtivo]);
  const estadoDe = (id?: string) => (id ? (etapas.find((e) => e.id === id)?.estado ?? null) : null);

  return (
    <nav className="gestao-side-nav nm" aria-label="Menu do Recipo">
      {grupos.map((g) => {
        if (g.href && g.itens.length === 0) {
          const pior = (g.pontos ?? [])
            .map((id) => estadoDe(id))
            .sort((x, y) => (PESO[y ?? ""] ?? 0) - (PESO[x ?? ""] ?? 0))[0];
          const on = ativo === g.id;
          return (
            <a
              key={g.id}
              className={on ? "nl nm-grupo on" : "nl nm-grupo"}
              href={g.href}
              aria-current={on ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                onNavigate(g.href!);
              }}
            >
              <Icone d={g.icone} />
              <span className="nl-nome">{g.nome}</span>
              {pior === "atencao" || pior === "falta" ? <Ponto estado={pior} /> : null}
            </a>
          );
        }
        const aberto = Boolean(abertos[g.id]);
        const pendencias = g.itens.filter((i) => PESO[estadoDe(i.ponto) ?? ""]).length;
        const contem = doAtivo === g.id;
        const idLista = `nm-${g.id}`;
        return (
          <div className="nm-bloco" key={g.id}>
            <button
              type="button"
              className={contem ? "nl nm-grupo contem" : "nl nm-grupo"}
              aria-expanded={aberto}
              aria-controls={idLista}
              onClick={() => setAbertos((atual) => ({ ...atual, [g.id]: !aberto }))}
            >
              <Icone d={g.icone} />
              <span className="nl-nome">{g.nome}</span>
              {!aberto && pendencias > 0 ? (
                <span className="nm-aviso" aria-label={`${pendencias} ${pendencias === 1 ? "pendência" : "pendências"}`}>
                  {pendencias}
                </span>
              ) : null}
              <Seta aberto={aberto} />
            </button>
            <div className="nm-itens" id={idLista} hidden={!aberto}>
              {g.itens.map((item) => {
                const on = ativo === item.id;
                const estado = estadoDe(item.ponto);
                return (
                  <a
                    key={item.id}
                    className={on ? "nl nm-item on" : "nl nm-item"}
                    href={item.href}
                    aria-current={on ? "page" : undefined}
                    onClick={(event) => {
                      event.preventDefault();
                      onNavigate(item.href!);
                    }}
                  >
                    <span className="nm-textos">
                      <span className="nl-nome">{item.label}</span>
                      {item.dica ? <span className="nm-dica">{item.dica}</span> : null}
                    </span>
                    {estado === "atencao" || estado === "falta" ? <Ponto estado={estado} /> : null}
                  </a>
                );
              })}
            </div>
          </div>
        );
      })}
    </nav>
  );
}
