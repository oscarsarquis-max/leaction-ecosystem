/**
 * Manual do gestor — conteúdo de inove4us.com.br/escola (público, geral, sem identificar escola).
 * Separado do manual do professor: o professor pode contratar sozinho, e os dois públicos não se misturam.
 *
 * Marcação dentro dos textos:
 *   [[Rótulo]]  → botão da tela, desenhado como o botão real
 *   {{Rótulo}}  → nome de campo, aba ou área da tela
 * Os rótulos são os do School em produção (0.2.0). Mudou um botão? Mude aqui também.
 */

export const PARTES = [
  {
    id: 'comecar',
    nome: 'Começar',
    resumo: 'Entrar no School e entender o menu: cada pessoa da gestão vê só a sua área.',
  },
  {
    id: 'secretaria',
    nome: 'Montar a escola',
    resumo: 'Na Secretaria Acadêmica: período, cursos, turmas, disciplinas, alunos, alocação dos professores e a agenda.',
  },
  {
    id: 'equipe',
    nome: 'Equipe',
    resumo: 'Convidar os professores, acompanhar cada um e cuidar das licenças.',
  },
  {
    id: 'editor',
    nome: 'Editor Pedagógico',
    destaque: true,
    resumo:
      'O coração da gestão pedagógica: a escola decide como cada metodologia é aplicada, o que o professor pode usar, como incluir cada aluno com PEI, e o que aproveitar das sugestões dos professores. Tudo o que é salvo aqui chega à Mesa do professor.',
  },
  {
    id: 'acompanhar',
    nome: 'Acompanhar',
    resumo: 'O Radar Pedagógico mostra o que aconteceu em sala; os recados levam a orientação da escola até a Mesa.',
  },
]

/** Zona do School exigida para a tarefa. */
export const ZONA = {
  todas: 'Toda a gestão',
  administrativo: 'Administrativo',
  operacional: 'Operacional',
  pedagogico: 'Pedagógico',
}

export const TAREFAS = [
  // ───────────────────────── COMEÇAR ─────────────────────────
  {
    id: 'entrar',
    parte: 'comecar',
    zona: 'todas',
    titulo: 'Entrar no School',
    paraQue: 'O School é a Torre de Controle da escola. Fica em um endereço próprio, separado da Mesa dos professores. Não há senha: você entra com o e-mail e um código que chega na hora.',
    caminho: ['school.inove4us.com.br', 'Acesso'],
    passos: [
      'Abra **school.inove4us.com.br**. Na tela {{Acesso}}, digite o seu e-mail em {{E-mail}} e toque em [[Continuar]].',
      'Chega no seu e-mail um código no formato **LA-XXXXXX**. Digite-o em {{Código de acesso}} e toque em [[Entrar]]. O código vale 15 minutos e só pode ser usado uma vez.',
      'O School abre no {{Radar Pedagógico}}, ou na primeira área que o seu perfil permite. No topo aparecem o nome da escola, o seu nome e as suas zonas.',
    ],
    print: { src: '/imagens/escola/01-acesso.webp', w: 512, h: 787, legenda: 'Acesso do School: e-mail e, em seguida, o código que chega por e-mail.', estreito: true },
    deuCerto: 'O nome da escola aparece no topo, com o menu das áreas que o seu perfil permite.',
    seTravar: [
      ['O código não chegou', 'Olhe o spam e a aba Promoções. Depois da contagem, toque em [[Reenviar código]].'],
      ['Apareceu “Criar minha escola”', 'Esse e-mail não está cadastrado em nenhuma escola. Toque em [[Voltar]] e confira o e-mail; se a sua escola já usa o School, peça à direção para cadastrar o seu e-mail.'],
      ['Entrei e vejo “Sem permissão”', 'Sua conta ainda não tem zona ativa. Peça à equipe inove4us para liberar a área de que você precisa.'],
    ],
  },
  {
    id: 'escola-gratuita',
    parte: 'comecar',
    zona: 'administrativo',
    titulo: 'Começar com a escola gratuita',
    paraQue: 'Para conhecer o School antes de contratar. A escola gratuita tem um usuário (você), não usa IA e não convida professores. O resto fica aberto: Secretaria, Editor Pedagógico, AEE, PEI e Radar.',
    caminho: ['school.inove4us.com.br', 'Acesso', 'Criar minha escola'],
    passos: [
      'Na tela {{Acesso}}, digite o seu e-mail e toque em [[Continuar]]. Se o e-mail ainda não tem escola, aparece {{Criar minha escola}}.',
      'Preencha {{Seu nome}}, {{Nome da escola}}, {{Cidade}} e {{UF}} e toque em [[Criar escola grátis]]. O código de acesso chega no seu e-mail; digite e entre.',
      'Uma faixa amarela no topo lembra o que o plano gratuito inclui. Quando quiser liberar professores e IA, toque em [[Ver planos]]: abre a compra de licenças da escola.',
    ],
    print: { src: '/imagens/escola/09-escola-gratuita.webp', w: 1160, h: 703, legenda: 'Escola gratuita: a faixa no topo e o convite de professores liberado só com plano.' },
    deuCerto: 'Você entra na sua escola, com a faixa {{Escola gratuita}} no topo e as três zonas liberadas para você.',
    seTravar: [
      ['O botão [[Convidar Professor]] está apagado', 'É o limite da escola gratuita. Com um plano, os convites ficam liberados.'],
      ['[[Gerar metodologia integrada]] está apagado', 'A IA não faz parte da escola gratuita. Escreva a versão da escola à mão ou contrate um plano.'],
      ['Contratei e a faixa continua', 'A escola é liberada quando o Action Hub confirma o pagamento. Boleto e Pix podem demorar; recarregue a página mais tarde.'],
    ],
  },
  {
    id: 'zonas',
    parte: 'comecar',
    zona: 'todas',
    titulo: 'O menu e quem vê o quê',
    paraQue: 'Cada pessoa da gestão trabalha numa zona. Assim, a secretaria não precisa mexer no pedagógico, e a coordenação não precisa mexer em cadastro.',
    caminho: ['Topo do School', 'Menu'],
    passos: [
      '**Pedagógico** (coordenação): {{Radar Pedagógico}}, {{Editor Pedagógico}} e {{Desempenho}}.',
      '**Operacional** (secretaria): {{Secretaria Acadêmica}}, com unidades, estrutura, alunos, agenda, planejamento escolar e mural.',
      '**Administrativo** (direção): {{Minha Equipe}} e licenças. Quem é administrativo vê também as áreas operacional e pedagógica.',
      'As zonas de cada pessoa aparecem como etiquetas no topo, ao lado do nome. No celular, o menu fica no botão de três linhas.',
    ],
    print: null,
    deuCerto: 'Cada pessoa encontra no menu exatamente as áreas do seu trabalho.',
    seTravar: [
      ['Uma área não aparece no meu menu', 'Ela é de outra zona. Fale com a direção ou com a equipe inove4us para liberar.'],
      ['Precisamos de mais uma pessoa na gestão', 'Por enquanto a equipe inove4us cadastra cada gestor com as zonas certas. Mande nome, e-mail e o que a pessoa faz.'],
    ],
  },

  // ───────────────────────── MONTAR A ESCOLA ─────────────────────────
  {
    id: 'periodo',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Unidade e período letivo',
    paraQue: 'Tudo no School pertence a um período letivo de uma unidade. É o primeiro cadastro, e a base de turmas, alocações e agenda.',
    caminho: ['Secretaria Acadêmica', 'Unidades / Estrutura Acadêmica'],
    passos: [
      'Na aba {{Unidades}}, confira se a sua unidade já está cadastrada. Se não estiver, toque em [[+ Nova unidade]]. Ao tocar numa unidade, abre a {{Ficha da unidade}}: {{Dados institucionais}}, {{Equipe gestora}} e {{Cursos oferecidos}}.',
      'Na aba {{Estrutura Acadêmica}}, toque em [[+ Novo período]]. Preencha {{Nome}} (ex.: 2026), {{Data início}}, {{Data fim}}, {{Ano letivo}} e {{Tipo}} (Anual, Semestral, Trimestral ou Modular). Toque em [[Salvar]].',
      'Com o período escolhido no topo da aba, a {{Estrutura do período}} mostra os cursos, as turmas e as disciplinas dele.',
    ],
    print: null,
    deuCerto: 'O período aparece selecionado no topo da Estrutura Acadêmica, e a aba {{Situação por período}} mostra a linha dele.',
    seTravar: [['Aparece “Crie ou selecione um período letivo para continuar”', 'Ainda não há período, ou nenhum está selecionado. Crie com [[+ Novo período]] ou escolha no seletor do topo.']],
  },
  {
    id: 'estrutura',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Cursos, disciplinas e turmas',
    paraQue: 'É o que o professor vê no Dia a Dia ao planejar: a turma, a disciplina e os temas oficiais da BNCC e do ENEM daquela disciplina.',
    caminho: ['Secretaria Acadêmica', 'Estrutura Acadêmica'],
    passos: [
      'Toque em [[+ Novo curso]] e dê o nome com a etapa e a série (ex.: Ensino Médio — 1ª série). Toque em [[Salvar]].',
      'No curso, em {{Disciplinas}}, toque em [[+ Associar disciplina]]. Prefira **Associar existente**: escolha em {{Disciplina do catálogo}}. O catálogo usa os nomes oficiais e liga a disciplina aos temas da BNCC e às habilidades do ENEM. Use **Criar nova** só para o que não existe no catálogo.',
      'Na disciplina, o campo {{Ementa}} recebe os tópicos da escola, **um por linha**. Eles aparecem para o professor como tópicos da ementa no Dia a Dia. Preencha também a {{Carga horária}}.',
      'Em {{Turmas}}, toque em [[+ Nova turma]]: {{Nome}} (ex.: 1ºA), {{Série / ano}}, {{Turno}} (Manhã, Tarde, Integral ou Noite) e {{Unidade}}. Toque em [[Salvar]].',
    ],
    print: { src: '/imagens/escola/02-estrutura.webp', w: 1120, h: 500, legenda: 'Estrutura Acadêmica: curso com disciplinas, turmas e alocação docente.' },
    deuCerto: 'O curso mostra as disciplinas e as turmas. Cada turma tem o botão [[+ Alocar professor]].',
    seTravar: [
      ['A disciplina não aparece no catálogo', 'Procure pelo nome oficial (ex.: Língua Portuguesa, não “Português”). Se não existir mesmo, use Criar nova e avise a equipe inove4us: sem catálogo, o professor fica sem os temas da BNCC.'],
      ['“Catálogo em uso”', 'A disciplina já tem alocação ou aula. Remova as alocações antes de trocar a disciplina do catálogo.'],
    ],
  },
  {
    id: 'alocacao',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Alocar os professores nas turmas',
    paraQue:
      'A alocação diz quem dá qual disciplina em qual turma. É ela que faz a turma e a disciplina aparecerem na Mesa do professor, prontas para planejar.',
    caminho: ['Secretaria Acadêmica', 'Estrutura Acadêmica', 'turma', '+ Alocar professor'],
    passos: [
      'Antes de alocar, convide o professor em [[Minha Equipe]] (veja 3.1). Professor convidado já pode ser alocado, mesmo antes de aceitar.',
      'Na turma, em {{Alocação docente}}, toque em [[+ Alocar professor]].',
      'Escolha a {{Disciplina do catálogo do curso}} e o {{Professor}}. Toque em [[Salvar]].',
      'Para trocar o professor, remova a alocação ([[Remover]]) e crie outra.',
    ],
    print: null,
    deuCerto: 'O nome do professor aparece na turma, em {{Alocação docente}}. Quando ele entra na Mesa, a turma e a disciplina já estão lá, em Instituições, como {{Conta institucional}}.',
    seTravar: [
      ['“Este curso ainda não tem disciplinas no catálogo”', 'Associe as disciplinas ao curso primeiro (2.2).'],
      ['O professor não vê a turma na Mesa', 'Confira se ele aceitou o convite (status em Minha Equipe). Se aceitou e não aparece, avise a equipe inove4us: existe uma ressincronização das alocações.'],
    ],
  },
  {
    id: 'alunos',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Cadastrar os alunos (um a um ou por planilha)',
    paraQue: 'Os alunos são a base do PEI e das turmas. A planilha resolve a turma inteira de uma vez.',
    caminho: ['Secretaria Acadêmica', 'Alunos'],
    passos: [
      'Para um aluno: [[+ Novo aluno]], com {{Nome}}, {{Matrícula}}, {{Turma}} e {{Data de nascimento}}.',
      'Para a turma inteira: escolha a turma no filtro e toque em [[Importar alunos]]. Na janela, toque em [[Baixar modelo CSV]] e preencha o modelo numa planilha (Excel ou Google Planilhas), salvando como CSV.',
      'Em {{Arquivo CSV}}, escolha o arquivo e toque em [[Analisar arquivo]]. A prévia mostra Total, Ok, Erros, Novos, Atualizações e Mudança de turma, linha por linha.',
      'Matrícula que já está em outra turma só muda se você autorizar na própria prévia. Sem autorização, essas linhas não são aplicadas.',
      'Toque em [[Confirmar importação]]. Nada é gravado antes disso.',
    ],
    print: { src: '/imagens/escola/03-importar-alunos.webp', w: 680, h: 370, legenda: 'Importar alunos: a prévia mostra cada linha antes de gravar.' },
    deuCerto: 'Os alunos aparecem na lista, filtrados pela turma.',
    seTravar: [
      ['A prévia mostra erros', 'Cada linha com erro diz o motivo (matrícula repetida, data inválida…). Corrija na planilha e analise de novo. As linhas Ok podem ser importadas mesmo assim.'],
      ['Acentos viraram símbolos estranhos', 'Salve o CSV como “CSV UTF-8” na planilha.'],
    ],
  },
  {
    id: 'agenda',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Agenda: dias letivos, feriados e eventos',
    paraQue: 'O calendário oficial da escola. Uma aula criada aqui vai direto para a agenda do professor.',
    caminho: ['Secretaria Acadêmica', 'Agenda'],
    passos: [
      'Para o calendário: [[+ Dia letivo / feriado]], com {{Título}}, {{Tipo}} (Dia letivo, Feriado, Avaliação ou Evento), {{Início}}, {{Fim}} e {{Unidade (opcional)}}. Sem unidade, vale para toda a instituição.',
      'Para um evento: [[+ Criar evento]]. Em {{Tipo}}, escolha Aula, Planejamento, Treinamento, Cívico ou Geral. Uma **Aula** pede {{Turma}} e {{Disciplina (com alocação nesta turma)}}, e cria um horário real na agenda do professor alocado.',
      'Em {{Público}}, escolha quem vê o evento. **Administradores** fica só para a gestão e não vai ao mural.',
    ],
    print: null,
    deuCerto: 'O evento aparece na Agenda da Secretaria. Se for aula, aparece também na agenda do professor, na Mesa.',
    seTravar: [
      ['“Sem alocação ativa nesta turma”', 'Aloque o professor na Estrutura Acadêmica (2.3) antes de criar a aula.'],
      ['Conflito de horário', 'O professor já tem algo no mesmo dia e turno. Só a Secretaria pode substituir: use o Planejamento Escolar com {{Substituição institucional}} (2.6).'],
    ],
  },
  {
    id: 'planejamento',
    parte: 'secretaria',
    zona: 'operacional',
    titulo: 'Planejamento Escolar: aulas enviadas à agenda do professor',
    paraQue: 'A Secretaria monta o esqueleto das aulas (data, turma, disciplina) e envia em lote. O professor recebe na agenda da Mesa e só completa o conteúdo.',
    caminho: ['Secretaria Acadêmica', 'Planejamento Escolar'],
    passos: [
      'Toque em [[+ Novo item]]. Escolha {{Turma}} e {{Disciplina (com alocação nesta turma)}}. O professor é o alocado.',
      'Preencha {{Título}}, {{Tipo}} (Aula ou Evento), {{Data}}, {{Hora início}} e {{Hora fim}}. Em {{Vincular a (opcional)}}, ligue a um item anterior para formar uma sequência.',
      'Para trocar uma aula já marcada, marque {{Substituição institucional}} e escolha o {{Item substituído}}.',
      'Os itens ficam como rascunho. Marque os que estão prontos e toque em [[Enviar selecionados pro Inove]].',
    ],
    print: null,
    deuCerto: 'O status do item muda para enviado, e a aula aparece na agenda do professor. [[Relatório do último envio]] mostra o que foi e o que não foi.',
    seTravar: [
      ['Status “Erro no envio”', 'Toque em [[Ver erro]]. Os casos mais comuns são professor sem aceite do convite ou choque de horário. Corrija e envie de novo.'],
      ['“Nenhuma disciplina com professor alocado nesta turma”', 'Aloque o professor primeiro (2.3).'],
    ],
  },

  // ───────────────────────── EQUIPE ─────────────────────────
  {
    id: 'convidar',
    parte: 'equipe',
    zona: 'administrativo',
    titulo: 'Convidar os professores',
    paraQue: 'O convite liga o professor à escola. Quando ele entra na Mesa, já encontra as turmas, as disciplinas, a agenda e os recados da escola.',
    caminho: ['Minha Equipe'],
    passos: [
      'Em {{E-mail do Professor}}, digite o e-mail **que o professor usa de verdade** e toque em [[Convidar Professor]]. Ele entra na lista como Pendente.',
      'Na linha do professor, toque em [[Disparar Convite Inove]]. Ele recebe o link de acesso por e-mail. O mesmo botão reenvia o convite.',
      'O professor abre o link, entra com o **mesmo e-mail** e recebe um código de acesso. Ao entrar, o status passa a Ativo.',
    ],
    print: { src: '/imagens/escola/04-minha-equipe.webp', w: 1160, h: 860, legenda: 'Minha Equipe: licenças, convite e lista de professores.' },
    deuCerto: 'O status do professor muda de Pendente para Ativo, e a {{Linha do tempo do vínculo}} marca o aceite.',
    seTravar: [
      ['O professor não recebeu', 'Peça para olhar o spam e confira se o e-mail está certo. Corrija se preciso e toque em [[Disparar Convite Inove]] de novo.'],
      ['O professor entrou com outro e-mail', 'A Mesa avisa que não conseguiu vincular à escola. Ele precisa sair e entrar com o e-mail do convite.'],
      ['Professor saiu da escola', 'Toque em [[Revogar]]. Ele perde o vínculo com a escola, e a licença fica livre.'],
      ['Aparece “Convidar professores faz parte dos planos pagos”', 'A escola está no plano gratuito. Toque em [[Ver planos]] para contratar licenças.'],
    ],
  },
  {
    id: 'acompanhar-professor',
    parte: 'equipe',
    zona: 'administrativo',
    titulo: 'Acompanhar cada professor',
    paraQue: 'Ver, sem perguntar, em que ponto cada professor está: aceitou, já deu aula, que metodologias usa.',
    caminho: ['Minha Equipe', 'professor', 'Extrato acadêmico'],
    passos: [
      'Na linha do professor, toque em [[Extrato acadêmico]].',
      '{{Linha do tempo do vínculo}}: Convite enviado, Aceite e Primeira aula registrada.',
      '{{Entrega acadêmica}}: planos aprovados e pendentes, e as metodologias que ele usou no Dia a Dia e no Desafio. {{Repertório recebido}}: o que a escola já mandou para ele.',
      '{{Habilitação para lecionar}} é um cadastro informativo das disciplinas que ele pode dar. Não trava a alocação.',
      'Em {{Avaliações declaradas}}, a gestão pode registrar uma nota de 0 a 10 com referência (ex.: 2026-1) e observação, com [[Salvar avaliação]].',
    ],
    print: null,
    deuCerto: 'Você sabe quem ainda não aceitou, quem aceitou e não deu aula, e quem está usando.',
    seTravar: [['“Sem aulas espelhadas ainda”', 'O professor ainda não registrou aula na Mesa. Se já aceitou o convite, vale um lembrete pessoal.']],
  },
  {
    id: 'licencas',
    parte: 'equipe',
    zona: 'administrativo',
    titulo: 'Licenças',
    paraQue: 'Cada professor ativo usa uma licença do plano da escola.',
    caminho: ['Minha Equipe', 'Licenças'],
    passos: [
      'No topo de Minha Equipe: {{Licenças contratadas}}, {{Licenças em uso}} (professores com vínculo ativo) e {{Licenças disponíveis}}.',
      'Para contratar ou ampliar, toque em [[Comprar licenças]]. Os planos são **Escola individual** (30 ou 100 licenças) e **Rede de escolas** (200 usuários), com o preço na própria tela. O pagamento é feito no Action Hub e as licenças entram sozinhas depois que ele confirma.',
      'Na escola gratuita, contratar um plano também libera os convites de professores e a IA.',
    ],
    print: null,
    deuCerto: 'As licenças disponíveis cobrem os professores que você ainda vai convidar.',
    seTravar: [['Convidados pendentes não aparecem em “em uso”', 'A licença só é contada quando o professor aceita. Considere os pendentes ao planejar a compra.']],
  },

  // ───────────────────────── EDITOR PEDAGÓGICO ─────────────────────────
  {
    id: 'editor-como-funciona',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Como o Editor Pedagógico conversa com a Mesa do professor',
    paraQue:
      'Antes de editar, vale entender as cinco peças. A escola não escreve aula por aula: ela define as regras do jogo, e cada professor joga dentro delas na Mesa.',
    caminho: ['Editor Pedagógico'],
    passos: [
      '**Padrão original inove4us.** São 39 metodologias de referência (PBL, Sala Invertida, Rotação por estações…), em quatro famílias: Indutivas, Agilidade, Contextuais e Dedutivas. O padrão é mantido pelo inove4us e não muda por conta da escola.',
      '**Versão da escola.** Começa igual ao padrão e é o texto que a escola ajusta ao seu jeito. **É ela que o professor vê** quando escolhe aquela metodologia no Dia a Dia ou no Desafio, como “regra da escola”.',
      '**O que o professor pode usar.** Cada metodologia tem {{Habilitar no Dia a Dia}} e {{Habilitar no Desafio}}. Desligada, ela some da lista do professor naquele ciclo.',
      '**Sugestões dos professores (curadoria).** No fechamento da aula, o professor pode sugerir um ajuste. A coordenação aprova, adapta ou não incorpora, sempre com um retorno, que chega na Mesa do professor. O que for aprovado pode virar a nova versão da escola.',
      '**Inclusão (PEI).** Na aba {{PEI (Adaptações)}}, a escola define como cada metodologia se adapta a cada condição (TEA, TDAH…) e mantém o PEI de cada aluno. O professor recebe o card adaptado ao escolher a metodologia para uma turma com aluno em PEI.',
    ],
    print: { src: '/imagens/escola/05-editor-lista.webp', w: 1040, h: 860, legenda: 'Editor Pedagógico: as metodologias por família, com estrelas de uso e os interruptores Dia a Dia / Desafio.' },
    deuCerto: 'Você sabe onde mexer para mudar o que o professor vê: texto (versão da escola), disponibilidade (interruptores), melhoria contínua (sugestões) e inclusão (PEI).',
    seTravar: [['As estrelas de uso estão vazias', 'Elas sobem conforme as sugestões aceitas no período. Escola nova começa sem estrelas.']],
  },
  {
    id: 'versao-escola',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Definir a versão da escola de uma metodologia',
    paraQue: 'Ajustar o roteiro de uma metodologia à realidade da escola: tempo de aula, espaços, combinados, avaliação. O professor passa a seguir esse texto.',
    caminho: ['Editor Pedagógico', 'Metodologias', 'metodologia'],
    passos: [
      'Na aba {{Metodologias}}, use {{Buscar metodologia pelo nome…}} ou o filtro de família. Toque na metodologia para abrir.',
      'Toque em [[Ver Padrão Original inove4us]] para ler a referência (somente leitura). Ela fica sempre disponível para comparar.',
      'Em {{Versão da Escola}}, edite o roteiro: um passo por linha, com o que o professor faz e quanto tempo leva. Escreva como a escola quer que aconteça.',
      'Em {{Observações da coordenação}}, registre as orientações institucionais que devem valer para todos (ex.: “sempre fechar com autoavaliação”). Elas também entram quando a IA compõe a versão integrada (4.5).',
      'Toque em [[Salvar Versão da Instituição]]. Ao salvar, você ratifica a versão oficial da escola, e o professor passa a ver esse texto.',
    ],
    print: { src: '/imagens/escola/06-versao-escola.webp', w: 1040, h: 1140, legenda: 'Metodologia aberta: versão da escola, observações da coordenação e sugestões dos professores.' },
    deuCerto: 'A metodologia mostra a data da modificação e o selo de versão da escola. Na Mesa, o professor que escolhe essa metodologia vê a “regra da escola”.',
    seTravar: [
      ['Quero voltar ao padrão', 'Abra [[Ver Padrão Original inove4us]], copie o texto para a Versão da Escola e salve.'],
      ['O professor diz que não mudou nada', 'A Mesa guarda a lista por alguns minutos. Peça para ele recarregar a página. Se continuar, avise a equipe inove4us.'],
      ['[[Gerar metodologia integrada]] está apagado', 'Na escola gratuita a IA não está incluída. Escreva a versão à mão ou toque em [[Ver planos]].'],
    ],
  },
  {
    id: 'habilitar',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Escolher o que o professor pode usar',
    paraQue: 'Focar o repertório da escola. Ex.: no começo do ano, liberar só seis metodologias no Dia a Dia e deixar as outras para o Desafio.',
    caminho: ['Editor Pedagógico', 'Metodologias'],
    passos: [
      'Na lista, cada metodologia tem dois interruptores: {{Habilitar no Dia a Dia}} e {{Habilitar no Desafio}}.',
      'Desligue o que a escola não quer naquele ciclo. A mudança é salva na hora.',
      'Combine com os professores antes: a metodologia some da lista deles na próxima vez que abrirem o seletor.',
    ],
    print: null,
    deuCerto: 'No Dia a Dia ou no Desafio, o professor só vê as metodologias habilitadas para aquele ciclo.',
    seTravar: [['Desliguei e um professor ainda usa', 'Aulas já planejadas mantêm a metodologia escolhida. A regra vale para os planejamentos novos.']],
  },
  {
    id: 'nova-metodologia',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Criar uma metodologia da escola',
    paraQue: 'A escola tem uma prática própria que não está entre as 39 (um projeto da casa, uma rotina de leitura). Vira uma metodologia como as outras.',
    caminho: ['Editor Pedagógico', 'Criar Metodologia da Escola'],
    passos: [
      'Toque em [[Criar Metodologia da Escola]].',
      'Preencha o nome, a {{Família}} (Indutivas, Agilidade, Contextuais ou Dedutivas), a {{Descrição}} e o {{Roteiro (uma etapa por linha)}}.',
      'Marque {{Habilitar no Dia a Dia}} e/ou {{Habilitar no Desafio}} e salve.',
    ],
    print: null,
    deuCerto: 'A metodologia aparece na lista com as outras e, se habilitada, no seletor do professor.',
    seTravar: [['Não sei em que família colocar', 'Indutivas partem de casos e perguntas; Dedutivas, de conceitos para a prática; Contextuais, da realidade da turma; Agilidade, de ciclos curtos com entregas.']],
  },
  {
    id: 'sugestoes',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Avaliar as sugestões dos professores (curadoria)',
    paraQue:
      'É a melhoria contínua da escola. O que funciona na sala de um professor pode virar regra para todos. E todo professor recebe uma resposta, sempre.',
    caminho: ['Radar Pedagógico', 'Curadoria pendente', 'Avaliar →'],
    passos: [
      'No {{Radar Pedagógico}}, em {{Central de ações}}, o quadro {{Curadoria pendente}} lista as sugestões novas; toque em [[Avaliar →]]. No Editor Pedagógico, a metodologia com sugestão mostra a etiqueta “1 sugestão p/ análise”, e o quadro {{Contribuição metodológica}}, no topo, resume a semana.',
      'Leia a sugestão com o contexto da aula (turma, data, professor).',
      'Escreva o {{Retorno ao docente}}. É **obrigatório**: o professor vê esse texto na Mesa.',
      'Decida: [[Aprovar]] (entra como está), [[Adaptar]] (entra com ajustes seus) ou [[Não incorporar agora]] (fica só naquela aula, e o professor recebe o retorno).',
      'Com uma ou mais sugestões incorporadas, toque em [[Gerar metodologia integrada]]. A IA junta a versão atual da escola, as observações da coordenação e as sugestões num roteiro único. **Revise o texto** e toque em [[Salvar Versão da Instituição]].',
    ],
    print: null,
    deuCerto: 'A sugestão sai da lista de pendentes, o professor vê o retorno na Mesa e, se for o caso, a versão da escola é atualizada.',
    seTravar: [
      ['“Incorpore ao menos uma sugestão de professor antes de gerar”', 'A versão integrada precisa de pelo menos uma sugestão aprovada ou adaptada.'],
      ['O texto gerado não ficou bom', 'Edite à mão antes de salvar, ou não salve: a versão anterior continua valendo.'],
    ],
  },
  {
    id: 'aee',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Diretrizes AEE por condição',
    paraQue:
      'A política da escola para cada condição (TEA, TDAH, deficiência visual…): como adaptar as metodologias. É a base de todos os PEIs e dos cards adaptados que o professor recebe.',
    caminho: ['Editor Pedagógico', 'PEI (Adaptações)', '1. Diretrizes AEE (Por Condição)'],
    passos: [
      'Na aba {{PEI (Adaptações)}}, abra {{1. Diretrizes AEE (Por Condição)}} e escolha a {{Condição / categoria AEE}}.',
      'À esquerda fica o {{Canônico Inove4us (somente leitura)}}: texto geral e campos de experiência de referência.',
      'Em {{Versão da Escola}}, escreva o {{Texto geral / política da escola}} e, nos {{Campos de Experiência (Adaptações Metodológicas)}}, o roteiro prático: como adaptar PBL, Sala Invertida etc. para essa condição.',
      'Toque em [[Salvar rascunho]] enquanto trabalha. Quando estiver pronto, [[Enviar para aprovação]]. Isso cria uma nova versão da condição. A {{Timeline de versionamento}}, embaixo, mostra cada versão com o status e as assinaturas; [[Ver Histórico de Versões]] abre o detalhe.',
      'A versão vale depois das duas assinaturas: [[Assinar como Coordenador]] e [[Assinar como Psicopedagogo]]. Assinada, aparece como **ativa**. As anteriores ficam no histórico de versões.',
    ],
    print: { src: '/imagens/escola/07-aee.webp', w: 1040, h: 960, legenda: 'Diretriz AEE por condição: canônico à esquerda, versão da escola e assinaturas.' },
    deuCerto: 'A condição mostra a versão ativa com as duas marcas (Coord. ✓ e Psicoped. ✓).',
    seTravar: [
      ['“Sem matriz ativa nesta condição”', 'Ainda não há versão assinada. Até lá, valem o canônico e o catálogo.'],
      ['Não temos psicopedagogo cadastrado', 'Peça à equipe inove4us para cadastrar a pessoa com a zona pedagógica. As duas assinaturas existem para que duas pessoas validem.'],
      ['[[Gerar adaptação integrada]] está apagado', 'Na escola gratuita a IA não está incluída. Escreva a adaptação à mão ou toque em [[Ver planos]].'],
    ],
  },
  {
    id: 'pei-aluno',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'PEI individual do aluno',
    paraQue: 'O plano de cada aluno com necessidade específica: barreiras, metas, recursos e como a escola vai avaliar. Fica versionado e assinado, com relatório de execução.',
    caminho: ['Editor Pedagógico', 'PEI (Adaptações)', '2. PEIs Individuais'],
    passos: [
      'Em {{2. PEIs Individuais}}, toque em [[Novo PEI individual]].',
      'Escolha o {{Aluno (Secretaria)}}: ele precisa estar cadastrado (2.4). Preencha {{Nome do responsável}}, {{Período letivo do PEI}} e {{Condição AEE}}.',
      'Descreva {{Perfil atual / habilidades}}, {{Barreiras identificadas}}, {{Metas de desenvolvimento}}, {{Recursos assistivos}} e {{Critérios de avaliação flexibilizados}}.',
      'Em {{Cronograma sumário das intervenções}}, use [[Adicionar intervenção]] para cada uma (intervenção, frequência, observação). Nos {{Campos de Experiência (Adaptação Metodológica Individual)}}, registre o que muda nas metodologias para esse aluno.',
      'Toque em [[Salvar PEI]]. Depois, as duas assinaturas, como na diretriz. Para mudar um PEI assinado, use [[Nova versão]]: o anterior fica no histórico.',
      'No fim do período, toque em [[Gerar Relatório de Execução do PEI]] para baixar o PDF com o que foi previsto e o que aconteceu em aula.',
    ],
    print: null,
    deuCerto: 'O PEI aparece na lista com a versão e as marcas Coord. e Psicoped. O professor da turma recebe as adaptações ao planejar.',
    seTravar: [
      ['“Nenhum aluno ativo na Secretaria desta instituição”', 'Cadastre os alunos primeiro (2.4).'],
      ['“Declare o período letivo neste PEI antes de gerar o Relatório”', 'Edite o PEI e escolha o {{Período letivo do PEI}}.'],
    ],
  },
  {
    id: 'adaptacoes-pratica',
    parte: 'editor',
    zona: 'pedagogico',
    titulo: 'Adaptações metodológicas na prática',
    paraQue: 'O cruzamento fino: como uma metodologia específica fica para uma condição específica. É exatamente o card que o professor recebe.',
    caminho: ['Editor Pedagógico', 'PEI (Adaptações)', '3. Adaptações Metodológicas na Prática'],
    passos: [
      'Em {{3. Adaptações Metodológicas na Prática}}, escolha a condição e abra a metodologia.',
      'Toque em [[Ver Base de Adaptação]] para ver os passos da metodologia já reescritos para a condição. É o que está em uso hoje.',
      'Em {{Sugestões dos Professores}}, escreva o {{Retorno ao docente}} (obrigatório) e toque em [[Incorporar]] no que funcionou em sala.',
      'Salve com [[Salvar Versão da Instituição]]. O catálogo original e a diretriz AEE nunca são sobrescritos: a escola ganha a sua versão.',
    ],
    print: null,
    deuCerto: 'A combinação condição × metodologia mostra a versão da escola, e o professor recebe esse card ao planejar para a turma com o aluno.',
    seTravar: [['Sem sugestões para esta metodologia', 'Ainda nenhum professor usou essa metodologia com essa condição. A base de adaptação continua valendo.']],
  },

  // ───────────────────────── ACOMPANHAR ─────────────────────────
  {
    id: 'radar',
    parte: 'acompanhar',
    zona: 'pedagogico',
    titulo: 'Ler o Radar Pedagógico',
    paraQue: 'O pulso da escola: o que foi dado, com qual método, que temas da BNCC já entraram em aula e o que está pendente. Sem nota única por professor.',
    caminho: ['Radar Pedagógico'],
    passos: [
      'Em {{Mesa de som · Filtros}}, escolha {{Unidade}}, {{Professor}}, {{Disciplina / Metodologia}} e o {{Período}} (Dia, Semana, Quinzena, Mês ou Ano). As setas andam no tempo; [[Limpar filtros]] volta ao padrão.',
      'Os blocos de cima respondem quatro perguntas: {{O que aconteceu neste recorte}} (planos, Dia a Dia × Desafio, pendentes e professores, sem nomes), {{Quais métodos a escola usou}}, {{Temas BNCC já dados em aula}} (cobertura por disciplina) e {{PEI que chegou à aula}} (quantos alunos com PEI tiveram adaptação aplicada).',
      'Em {{Explorar o recorte}}, alterne entre {{Linha do Tempo}}, {{Agenda}} e {{Lista}}, e veja por {{Disciplina}} ou {{Horário}}. As cores seguem a {{Legenda}}: Dia a Dia (verde), Desafio (laranja), Evento escolar, planejado ou encerrado; contorno lilás = aula com sugestão para a curadoria; (!) = ocorrência.',
      'Toque em [[Ver mesa →]] numa aula para abrir o {{Espelho da Mesa}}: o quadro do professor, o diário de bordo de cada movimento e a sugestão à coordenação, se houver.',
    ],
    print: { src: '/imagens/escola/08-radar.webp', w: 1200, h: 1249, legenda: 'Radar Pedagógico: filtros, blocos do recorte e a central de ações.' },
    deuCerto: 'Você responde, sem perguntar a ninguém, o que foi trabalhado na semana e onde há pendência.',
    seTravar: [['“Nenhum plano de aula ainda nesta visão”', 'Os professores ainda não registraram aulas no recorte. Amplie o período ou confira, em Minha Equipe, quem já aceitou o convite.']],
  },
  {
    id: 'recados',
    parte: 'acompanhar',
    zona: 'todas',
    titulo: 'Mandar recados para os professores',
    paraQue: 'Os recados da escola aparecem no topo da Mesa do professor, em “Da sua escola”. Há dois jeitos, para dois usos.',
    caminho: ['Radar Pedagógico › Quadro de Avisos', 'ou Secretaria Acadêmica › Mural / Comunicações'],
    passos: [
      '**Aviso pedagógico, curto e fixo** (coordenação): no Radar, em {{Quadro de Avisos}}, escreva o texto (ex.: “Nesta semana, priorize a rotina de fechamento com os alunos”). Se quiser, restrinja a uma {{Disciplina (opcional)}} ou {{Turma (opcional)}} e toque em [[Publicar aviso]]. Ele fica no topo da Mesa até você tocar em [[Desativar]].',
      '**Comunicado com data e público** (secretaria): em Secretaria Acadêmica › {{Mural / Comunicações}}, toque em [[+ Publicar comunicado]]. Preencha {{Título}}, {{Descrição}}, {{Tipo}} (Reunião pedagógica ou Evento escolar), {{Público}} (Professores, Toda a instituição, Unidade, Turma ou Disciplina), {{Início}} e {{Fim}}.',
      'Regra prática: orientação de sala é **aviso**; reunião, data e evento são **comunicado**.',
    ],
    print: null,
    deuCerto: 'O professor vê o recado no topo da Mesa, em “Da sua escola”, na próxima vez que abrir.',
    seTravar: [['O professor não viu', 'Confira o público (turma e disciplina certas) e se o aviso não foi desativado. O professor precisa ter aceitado o convite.']],
  },
]

export const AJUDA =
  'Travou e não achou aqui? Escreva para a equipe inove4us, pelo contato informado na contratação, contando o que você tentava fazer, em que tela e o que apareceu.'
