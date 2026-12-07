/**
 * Manual do professor — conteúdo do /treinamento (público, geral, sem identificar escola).
 *
 * Marcação dentro dos textos:
 *   [[Rótulo]]  → botão da tela, desenhado como o botão real
 *   {{Rótulo}}  → nome de campo ou área da tela
 * Os rótulos são os da interface em produção (v2.3.19+). Mudou um botão? Mude aqui também.
 */

export const PARTES = [
  {
    id: 'cadastro',
    nome: 'Cadastro',
    resumo: 'Entrar pela primeira vez e deixar sua estrutura pronta: com a escola no School ou por conta própria.',
  },
  {
    id: 'dia-a-dia',
    nome: 'Dia a Dia',
    resumo: 'A aula de ~50 min: planejar a partir da BNCC, do ENEM, da ementa ou do programa de um Curso Aberto, projetar e conduzir.',
  },
  {
    id: 'desafio',
    nome: 'Desafio',
    resumo: 'O projeto da turma: do problema real ao plano em cards, organizado em aulas e registrado no diário de bordo.',
  },
]

/** Para quem vale a tarefa. */
export const PUBLICO = {
  todos: 'Todos',
  school: 'Escola com School',
  solo: 'Sem School',
}

export const TAREFAS = [
  // ───────────────────────── CADASTRO ─────────────────────────
  {
    id: 'entrar-convite',
    parte: 'cadastro',
    publico: 'school',
    titulo: 'Entrar pelo convite da escola',
    paraQue:
      'Sua escola usa o inove4us School e cadastrou você. O convite liga sua conta à escola: turmas, disciplinas e recados da coordenação já chegam prontos.',
    caminho: ['E-mail do convite', 'Acesso', 'Mesa do Inovador'],
    passos: [
      'Abra o e-mail de convite da sua escola e clique no botão do convite. Ele abre a tela {{Acesso}} do inove4us.',
      'Em {{E-mail}}, use **o mesmo e-mail que recebeu o convite** e toque em [[Continuar]].',
      'Chega um código no seu e-mail, no formato LA-XXXXXX. Digite em {{Código de acesso}} e toque em [[Entrar]]. O código vale 15 minutos e só pode ser usado uma vez.',
      'A {{Mesa do Inovador}} abre e a Nina apresenta a tela. Siga o tour até o fim.',
    ],
    print: { src: '/imagens/treinamento/01-acesso-codigo.webp', w: 514, h: 620, legenda: 'Tela Acesso, etapa do código.', estreito: true },
    deuCerto:
      'No topo da Mesa aparece o selo da escola. Em [[Instituições]] está escrito {{Conta institucional}}, com a estrutura que a Secretaria cadastrou.',
    seTravar: [
      ['O código não chegou', 'Olhe o spam e a aba Promoções. Depois da contagem, toque em [[Reenviar código]]. Se ainda não chegar, confirme com a coordenação qual e-mail foi cadastrado.'],
      ['Apareceu o aviso “Não conseguimos vincular sua conta à escola”', 'Você entrou com um e-mail diferente do convite. Toque em [[Sair]], volte ao e-mail do convite e entre com o endereço que recebeu o convite. [[Entrar mesmo assim]] abre a Mesa sem a ligação com a escola.'],
      ['“Código inválido ou expirado”', 'O código passou de 15 minutos ou foi digitado errado 5 vezes. Toque em [[Voltar]] e peça um novo.'],
    ],
  },
  {
    id: 'criar-conta',
    parte: 'cadastro',
    publico: 'solo',
    titulo: 'Criar a conta por conta própria',
    paraQue: 'Você vai usar o inove4us sem uma escola no School: como professor independente, para testar ou antes de a escola aderir.',
    caminho: ['inove4us.com.br/acesso', 'Cadastro', 'Mesa do Inovador'],
    passos: [
      'Abra inove4us.com.br/acesso, digite seu {{E-mail}} e toque em [[Continuar]].',
      'Como o e-mail é novo, a tela pede {{Nome}}, {{E-mail}} e {{Empresa}}. Empresa é opcional: se você é professor independente, deixe em branco.',
      'Toque em [[Gerar e enviar código]]. Digite o código recebido em {{Código de acesso}} e toque em [[Entrar]].',
      'Na Mesa, o botão do topo mostra quantos desafios você tem (ex.: [[3 desafios]]). Cada desafio estruturado usa um. Para ver os planos, toque em [[Ver planos]].',
    ],
    print: { src: '/imagens/treinamento/02-acesso-cadastro.webp', w: 514, h: 620, legenda: 'Primeiro acesso: nome, e-mail e empresa (opcional).', estreito: true },
    deuCerto: 'A Mesa do Inovador abre com o seu nome no topo.',
    seTravar: [
      ['Quero registrar aulas no Dia a Dia e o botão não aparece', 'No plano gratuito, o Dia a Dia fica só para consulta. Registrar aulas exige o plano Profissional ou Mentor, ou uma conta da escola. Toque em [[Ver planos]].'],
      ['Já tinha conta e caiu no cadastro', 'Confira se digitou o e-mail certo. Com um e-mail já cadastrado, a tela vai direto para o código.'],
    ],
  },
  {
    id: 'estrutura',
    parte: 'cadastro',
    publico: 'solo',
    titulo: 'Montar sua estrutura: instituição, período, curso, turma e disciplina',
    paraQue:
      'É o que liga suas aulas ao currículo. Com curso e disciplina cadastrados, o Dia a Dia oferece os temas da BNCC, as habilidades do ENEM e os tópicos da sua ementa. Para um curso fora da BNCC e do ENEM, o Curso Aberto usa o programa que você escreve (próxima tarefa). A estrutura é opcional: dá para criar aulas avulsas sem ela.',
    caminho: ['Mesa do Inovador', 'Instituições'],
    passos: [
      'Na Mesa, toque em [[Instituições]]. Em {{Nova instituição}}, preencha {{Nome}} e {{Tipo}} (Escola, Faculdade, Curso técnico…), e se quiser {{Rede}}, {{Segmento}}, {{Cidade}} e {{UF}}. Toque em [[Cadastrar]].',
      'Toque na instituição criada. Em {{Períodos letivos}}, preencha {{Rótulo}} (ex.: 2026), {{Ano letivo}}, {{Tipo}}, {{Início}} e {{Fim}}. Marque **Marcar como período em curso desta instituição** e toque em [[Adicionar período]].',
      'No período, toque em [[Cursos]]. Em {{Novo curso}}, escreva o curso e a série (ex.: Ensino Médio — 3º ano), escolha o {{Nível}} e toque em [[Adicionar curso]]. A série no nome ajuda a encontrar os temas BNCC do ano certo.',
      'Dentro do curso, em {{Nova turma}}, cadastre cada turma (ex.: 3ºA manhã) com [[Adicionar turma]].',
      'Em {{Disciplinas}}, deixe o {{Tipo}} em **Disciplina regular**. Em {{Nova disciplina}}, use o nome oficial (ex.: Matemática, Língua Portuguesa). Na {{Ementa}}, escreva **um tópico por linha**. Toque em [[Adicionar disciplina]]. Se o curso não segue a BNCC nem o ENEM (oratória, robótica, um curso livre), escolha **Curso Aberto**: veja a próxima tarefa.',
    ],
    print: { src: '/imagens/treinamento/03-instituicoes.webp', w: 1120, h: 790, legenda: 'Instituições: cadastro da instituição e dos períodos letivos.' },
    deuCerto: 'No Dia a Dia, ao planejar uma aula, a sua instituição, o período, o curso e a disciplina aparecem para escolher, junto com os temas.',
    seTravar: [
      ['A disciplina não mostra temas BNCC', 'Use o nome oficial da disciplina e a série no nome do curso. Sem catálogo BNCC, os tópicos da ementa continuam aparecendo.'],
      ['Meu curso não tem BNCC nem ENEM', 'Cadastre como **Curso Aberto**, com o seu programa de tópicos e objetivos. Veja a próxima tarefa.'],
      ['Já tenho minhas aulas numa planilha', 'Na Mesa, toque em [[Importar]], envie a planilha, confira as linhas em {{Conferir e ajustar}} e confirme. Nada é gravado antes de você confirmar.'],
    ],
  },
  {
    id: 'curso-aberto',
    parte: 'cadastro',
    publico: 'solo',
    titulo: 'Criar um Curso Aberto com programa próprio',
    paraQue:
      'Para cursos fora da BNCC e do ENEM (oratória, robótica, um curso livre, uma formação da empresa). Você entra com o programa (tópicos e objetivos) e as aulas são planejadas em torno dele, com conteúdo sugerido escrito para o público do curso.',
    caminho: ['Mesa do Inovador', 'Instituições', 'Cursos'],
    passos: [
      'Monte a instituição, o período e o curso como na tarefa anterior. Dentro do curso, em {{Tipo}}, escolha **Curso Aberto**.',
      'Dê o nome em {{Nome do Curso Aberto}} e diga para quem é em {{Público do curso}} (ex.: adultos iniciantes, ensino médio, equipe comercial). A IA escreve o conteúdo sugerido para esse público.',
      'Em {{Programa do curso}}, escreva **uma linha por tópico, no formato Tópico | Objetivo**. Dá para colar direto de uma planilha (coluna de tópico ao lado da de objetivo) ou tocar em [[Importar CSV]] com as colunas topico e objetivo. Toque em [[Ver exemplo]] para ver o formato.',
      'Confira a {{Prévia}}: cada tópico aparece numerado com o seu objetivo. Linhas com problema (sem objetivo, repetidas) aparecem em vermelho para corrigir. Toque em [[Adicionar Curso Aberto]].',
      'No Dia a Dia, escolha esse curso no vínculo. No lugar da BNCC e do ENEM aparece o {{Programa do curso}}: toque nos tópicos da aula, depois em [[Gerar conteúdo sugerido]]. Se a {{Meta do ciclo}} estiver vazia, o objetivo do tópico entra nela (é o “Hoje vamos aprender” dos slides), e os tópicos já dados em outras aulas ficam marcados com a data.',
    ],
    print: [
      { src: '/imagens/treinamento/11-curso-aberto-programa.webp', w: 760, h: 1431, legenda: 'Curso Aberto: público, programa em “Tópico | Objetivo” e a prévia apontando a linha a corrigir.', estreito: true },
      { src: '/imagens/treinamento/12-curso-aberto-dia-a-dia.webp', w: 900, h: 705, legenda: 'No Dia a Dia, o programa do curso no lugar da BNCC e do ENEM, com o tópico já dado marcado pela data.', medio: true },
    ],
    deuCerto: 'Na lista de disciplinas, o curso aparece com a etiqueta {{Curso Aberto}}, o número de tópicos e o público. No Dia a Dia, o programa aparece no lugar dos temas BNCC/ENEM, e a apresentação da aula traz um slide por tópico.',
    seTravar: [
      ['A prévia diz “Falta o objetivo”', 'Cada linha precisa do separador | entre o tópico e o objetivo (também valem ponto e vírgula ou tabulação, como vem da planilha).'],
      ['O Curso Aberto entra no Desafio?', 'Não. O Curso Aberto é para o Dia a Dia: programa e aulas. Também não há matrícula de alunos.'],
      ['Mudei o programa depois', 'Edite o curso e salve. As próximas aulas já usam o programa novo; as aulas antigas mantêm os tópicos que já tinham.'],
    ],
  },
  {
    id: 'estrutura-escola',
    parte: 'cadastro',
    publico: 'school',
    titulo: 'Conferir as turmas e disciplinas que a escola alocou',
    paraQue: 'Na conta da escola, a estrutura vem da Secretaria do School. Você só confere se as suas turmas e disciplinas estão lá.',
    caminho: ['Mesa do Inovador', 'Instituições'],
    passos: [
      'Na Mesa, toque em [[Instituições]]. O aviso {{Conta institucional}} confirma que a estrutura vem da escola.',
      'Toque no período e depois em [[Cursos]] para ver as turmas e disciplinas alocadas a você.',
    ],
    print: null,
    deuCerto: 'Suas turmas e disciplinas aparecem e são as mesmas que você vai escolher no Dia a Dia.',
    seTravar: [
      ['Falta uma turma ou disciplina', 'Só a Secretaria altera. Fale com a coordenação. Assim que alocarem, a estrutura aparece aqui sozinha.'],
      ['Aparece “Aguardando espelho da escola”', 'A Secretaria ainda não alocou nada para você. Fale com a coordenação.'],
    ],
  },

  // ───────────────────────── DIA A DIA ─────────────────────────
  {
    id: 'planejar-aula',
    parte: 'dia-a-dia',
    publico: 'todos',
    titulo: 'Planejar a aula de amanhã',
    paraQue:
      'Montar o ciclo de ~50 min de uma aula. O conteúdo sai do tema oficial (BNCC ou ENEM) e da sua ementa, ou do programa de um Curso Aberto, e você ajusta antes de salvar.',
    caminho: ['Mesa do Inovador', 'Dia a Dia', 'Planejar Nova Aula'],
    passos: [
      'Na Mesa, toque em [[Dia a Dia]] e depois em [[Planejar Nova Aula]].',
      'Em {{Planejamento escolar (opcional)}}, escolha {{Instituição / Escola}}, {{Período letivo}}, {{Curso}} e {{Disciplina}}. É a disciplina que traz os temas.',
      'Em {{Tema da aula}}, toque nos temas das colunas **BNCC (catálogo)**, **ENEM (habilidades)** e **Ementa da escola**. Pode combinar mais de um. Use a busca por palavra (ex.: frações). Os escolhidos vão para {{Temas selecionados}}, onde [[Remover]] desfaz a escolha. **Num Curso Aberto**, as colunas dão lugar ao {{Programa do curso}}: toque nos tópicos da aula (os já dados em outra aula mostram a data). Eles vão para {{Tópicos desta aula}}, e o objetivo do primeiro tópico entra em {{Meta do ciclo}} se o campo estiver vazio.',
      'Toque em [[Gerar conteúdo sugerido]]. Para cada tema oficial, ou cada tópico do programa, chegam pontos-chave, vocabulário, um equívoco comum, uma analogia, a pergunta de abertura, as perguntas prováveis da turma e o material. No Curso Aberto, o texto é escrito para o público do curso, a partir do objetivo do tópico. Se o mesmo tema já foi gerado para o mesmo ano (ou o mesmo tópico para o mesmo curso), o conteúdo vem na hora, sem custo.',
      'Preencha {{Data na agenda}} e {{Turma (time)}}. Em {{Meta do ciclo}}, diga o que o time entrega ao fim dos 50 min (opcional).',
      'Revise as 4 estações: {{1 · Acolhida}}, {{2 · Conteúdo}} (já vem com o conteúdo sugerido, corte e ajuste à sua turma), {{3 · Dinâmica}} (escolha a metodologia na lista [[Selecione a metodologia…]] ou em [[Escolher dinâmica]]; o roteiro passo a passo aparece logo abaixo) e {{4 · Fechamento}}.',
      'Toque em [[Salvar e colocar na agenda]].',
    ],
    print: { src: '/imagens/treinamento/04-dia-a-dia-tema.webp', w: 1160, h: 830, legenda: 'Dia a Dia: vínculo, temas BNCC / ENEM / ementa e o botão de gerar.' },
    deuCerto: 'A aula aparece na lista do Dia a Dia como {{Planejado}} e entra na agenda e no grafo da Mesa, na data escolhida.',
    seTravar: [
      ['[[Gerar conteúdo sugerido]] está apagado', 'Escolha pelo menos um tema da BNCC ou uma habilidade do ENEM. Um tópico de ementa sozinho não gera conteúdo: ele vai para os slides como tema da aula. Num Curso Aberto, escolha pelo menos um tópico do programa.'],
      ['Esperava o programa do curso e vieram as colunas BNCC / ENEM', 'A disciplina escolhida está como Disciplina regular. Em [[Instituições]], edite-a e mude o {{Tipo}} para **Curso Aberto**.'],
      ['Aparece “Sem catálogo BNCC aprovado ainda e sem ementa em tópicos”', 'A disciplina não tem catálogo nem ementa. Confira se escolheu a disciplina certa. Sem School, cadastre a ementa em [[Instituições]]; com School, fale com a coordenação.'],
      ['A geração demora', 'Leva uns 10 segundos por tema. Enquanto isso, preencha a data, a turma e as estações. O que você já escreveu não se perde.'],
      ['Ao escolher a metodologia apareceu um quadro roxo', 'É a adaptação AEE: a turma tem aluno com PEI cadastrado e o card adaptado já vem pronto. Leia antes da aula.'],
    ],
  },
  {
    id: 'apresentar-aula',
    parte: 'dia-a-dia',
    publico: 'todos',
    titulo: 'Projetar a aula para a turma',
    paraQue: 'Slides prontos da aula, montados do seu plano e do tema oficial (ou dos tópicos do Curso Aberto), para projetar ou imprimir. As suas notas ficam num painel só seu.',
    caminho: ['Dia a Dia', 'Apresentação'],
    passos: [
      'No Dia a Dia, no cartão da aula, toque em [[Apresentação]]. Dentro do plano, use [[Apresentação da aula]], no topo.',
      'Avance com as setas do teclado ou tocando nas laterais do slide. A tecla F ou o botão [[Tela cheia]] abre a projeção.',
      'A tecla N ou o botão [[Notas do professor]] abre as notas: material para separar, perguntas prováveis com respostas, como executar cada passo e adaptações. **Feche as notas antes de projetar.**',
      'Para levar impresso ou mandar a alguém, toque em [[Baixar PDF]]. Sai um slide por página, sem as notas.',
    ],
    print: { src: '/imagens/treinamento/05-apresentacao.webp', w: 1200, h: 712, legenda: 'Apresentação da aula: um slide por vez, notas fechadas.' },
    deuCerto: 'O contador “Slide 1 de N” aparece no topo e os slides mostram abertura, objetivo, o essencial, palavras-chave, a dinâmica e o fechamento.',
    seTravar: [
      ['Aparece a faixa “Gerando o conteúdo sugerido…”', 'O tema da aula ainda não tinha conteúdo sugerido. A apresentação gera sozinha uma vez (uns 10 segundos por tema) e os slides se completam. Da próxima vez, para você e para qualquer professor com o mesmo tema e ano, ele já vem pronto.'],
      ['Aparece “Sem créditos de IA para gerar…”', 'Os slides mostram o texto oficial da habilidade (no Curso Aberto, o objetivo do tópico). Com créditos de novo, abra a apresentação outra vez.'],
      ['Mudei o plano e o slide não mudou', 'A apresentação usa a última versão **salva**. Salve o plano e abra de novo.'],
    ],
  },
  {
    id: 'conduzir-aula',
    parte: 'dia-a-dia',
    publico: 'todos',
    titulo: 'Conduzir a aula e registrar',
    paraQue: 'Durante a aula, o quadro mostra em que estação a turma está. No fim, a retroalimentação registra como foi e alimenta o seu resumo do período.',
    caminho: ['Dia a Dia', 'Abrir', 'Iniciar Aula'],
    passos: [
      'No Dia a Dia, toque em [[Abrir]] na aula do dia e depois em [[▶️ Iniciar Aula]]. A tela vira o {{Modo Aula}}, com o roteiro dos 50 min.',
      'Mova os cards entre {{Para Fazer}}, {{Fazendo}} e {{Pronto}} conforme a turma avança. Cada movimento pede uma {{Observação de implementação}}: escreva ou dite uma frase sobre o que aconteceu e toque em [[Confirmar movimentação]].',
      'Pode fechar o notebook: a aula continua em execução até você encerrar.',
      'No fim, toque em [[⏹️ Encerrar Aula]] e responda a {{Retroalimentação da aula}}: se o objetivo foi atingido, o engajamento da turma (Alto, Médio ou Baixo) e se a estrutura atendeu. O comentário é opcional.',
    ],
    print: { src: '/imagens/treinamento/06-modo-aula.webp', w: 480, h: 370, legenda: 'Observação de implementação ao mover um card.', estreito: true },
    deuCerto: 'A aula passa a {{Realizado}} na lista do Dia a Dia e entra em [[Meu resumo do período]].',
    seTravar: [
      ['Não acho a aula de hoje', 'O Dia a Dia lista as aulas por data. Confira se a {{Data na agenda}} do plano é a de hoje.'],
      ['Comecei sem querer', 'Encerre e responda à retroalimentação dizendo o que houve. A próxima aula começa do zero.'],
    ],
  },

  // ───────────────────────── DESAFIO ─────────────────────────
  {
    id: 'criar-desafio',
    parte: 'desafio',
    publico: 'todos',
    titulo: 'Criar um desafio',
    paraQue:
      'Transformar um problema real da turma num projeto com método. Você descreve a situação, a inove4us organiza causas e hipóteses e devolve o plano em cards.',
    caminho: ['Mesa do Inovador', '+ Desafio'],
    passos: [
      'Na Mesa, toque em [[+ Desafio]]. A barra do topo mostra as 4 etapas: Problema, Estruturação, Hipóteses e Método inove4us.',
      '**Etapa 1 · O Problema.** Se quiser, ligue o desafio à sua disciplina em {{Planejamento escolar (opcional)}}. Em {{Problema / situação a enfrentar}}, conte a situação da turma com as suas palavras. Não precisa colar o plano de aulas. Para ver como fica, toque em [[Usar exemplo]]. Em {{Detalhes opcionais}}, informe objetivo, curso, duração, contexto e, se já decidiu, a {{Metodologia desejada}}.',
      'Toque em [[Estruturar com a inove4us]]. Leva cerca de 1 minuto e usa 1 desafio do seu saldo.',
      '**Etapa 2 · A Estruturação.** Leia o {{Resumo da análise}}. Se faltar um detalhe observável, use {{Complemento opcional}}: ele soma ao relato e gera nova análise, usando mais 1 desafio. Toque em [[Avançar para Hipóteses]].',
      '**Etapa 3 · Três caminhos para a turma.** Escolha o card que combina com a sua sala, confira a {{Hipótese de Aprendizado}} e toque em [[Gerar Plano de Aula]].',
      '**Etapa 4 · Método inove4us.** O plano chega em cards: cada card é um momento do projeto, com objetivo, como fazer, dica e tempo.',
    ],
    print: { src: '/imagens/treinamento/07-desafio-problema.webp', w: 680, h: 1350, legenda: 'Etapa 1: o problema contado pelo professor.', estreito: true },
    deuCerto: 'O desafio aparece na Mesa do Inovador, na lista de desafios, com os cards prontos.',
    seTravar: [
      ['A estruturação demora', 'É normal levar cerca de 1 minuto. Não feche a página. Se der erro, toque de novo: o texto que você escreveu continua lá.'],
      ['Nenhum dos três caminhos serve', 'Volte à Etapa 2 e acrescente um detalhe no {{Complemento opcional}}. Os caminhos são refeitos a partir dele.'],
      ['Acabaram os desafios do saldo', 'Toque no botão de desafios no topo da Mesa ou em [[Ver planos]].'],
      ['Meu Curso Aberto não aparece no {{Planejamento escolar (opcional)}}', 'É assim mesmo: o Curso Aberto vale para o Dia a Dia (programa e aulas) e não entra no Desafio. Crie o desafio sem vínculo ou ligado a uma disciplina regular.'],
    ],
  },
  {
    id: 'organizar-aulas',
    parte: 'desafio',
    publico: 'todos',
    titulo: 'Organizar o desafio em aulas',
    paraQue: 'Dizer em que aula a turma faz cada card. Só depois disso os cards podem andar no quadro.',
    caminho: ['Mesa do Inovador', 'seu desafio', 'Organizar em aulas'],
    passos: [
      'Na Mesa, abra o desafio na lista. Na {{Mesa do Desafio}}, toque em [[Organizar em aulas]]. Na Mesa da aula, o botão é [[Registrar aula(s)]].',
      'O jeito rápido: em {{Montar as aulas automaticamente}}, informe {{Minutos por aula}} e de quanto em quanto tempo há aula ({{Uma aula a cada}}), e toque em [[Montar aulas]]. Os cards sem aula são distribuídos na ordem do método, cabendo no tempo de cada aula.',
      'Confira cada aula: {{Data}}, {{Turma}} e {{Turno}}. [[Prosseguimento]] continua o quadro de onde parou; [[Começar do início]] zera o quadro para essa turma.',
      'Em {{Cards desta aula}}, o texto “o que a turma faz” já vem do card. Ajuste se quiser: a mudança vale só para essa aula, e o card não muda.',
      'Para uma aula a mais, toque em [[+ Outra aula]] e marque os cards que a turma vai retomar. Depois toque em [[Salvar a aula]] (ou [[Salvar as N aulas]]).',
    ],
    print: { src: '/imagens/treinamento/08-organizar-aulas.webp', w: 768, h: 960, legenda: 'Organizar o desafio em aulas.' },
    deuCerto: 'Cada card mostra quantas aulas tem vinculadas, e a lista de aulas aparece na Mesa do Desafio. Os cards que já estavam em andamento continuam na mesma coluna.',
    seTravar: [
      ['“Todos os cards já têm aula”', 'O botão automático só distribui cards sem aula. Para uma aula extra, use [[+ Outra aula]] e escolha os cards à mão.'],
      ['Erro de horário ao salvar', 'Já existe outra aula sua no mesmo dia, turma e turno. Mude o turno, a turma ou a data.'],
    ],
  },
  {
    id: 'pei',
    parte: 'desafio',
    publico: 'todos',
    titulo: 'Adaptar um card para inclusão (PEI)',
    paraQue: 'Gerar a versão de um card para um aluno com necessidade específica, sem refazer o plano.',
    caminho: ['Mesa da aula', 'card', 'ícone de quebra-cabeça'],
    passos: [
      'No card, toque no ícone de quebra-cabeça.',
      'Escolha o perfil: TEA, TDAH, Altas Habilidades, Deficiência Intelectual, Visual, Auditiva, Física, Dislexia ou Outras Dificuldades Severas.',
      'Se quiser, informe o nome do aluno. Ele aparece só para você e **nunca é projetado** nos slides.',
      'O card de adaptação aparece logo abaixo do card original, marcado com o perfil.',
    ],
    print: null,
    deuCerto: 'O card com a faixa {{PEI · perfil}} aparece abaixo do original e entra na aula junto com ele.',
    seTravar: [['A adaptação veio genérica', 'Abra o card e acrescente no {{Fechamento da aula}} o que funcionou com o aluno. O registro fica no diário de bordo.']],
  },
  {
    id: 'conduzir-desafio',
    parte: 'desafio',
    publico: 'todos',
    titulo: 'Conduzir a aula do desafio e fechar o diário de bordo',
    paraQue: 'Projetar a aula, mover os cards durante a execução e registrar como foi. O relato libera os cards para {{Pronto}}.',
    caminho: ['Mesa do Desafio', 'aula', 'Mesa da aula'],
    passos: [
      'Abra a aula do dia. Em {{Aula em execução / foco}}, confira a aula escolhida e toque em [[Apresentação desta aula]] para projetar. Na Mesa do Desafio, o mesmo botão aparece na lista de aulas como [[Apresentação da aula]].',
      'Toque em [[Marcar aula em execução]]. Os cards da aula vão para {{Fazendo}}.',
      'Durante a aula, mova os cards entre {{Para Fazer}} e {{Fazendo}}. Cada movimento pede a {{Observação de implementação}}.',
      'No fim, toque em [[Registrar e concluir aula]]. Em {{Fechamento da aula}}, escolha como foi (Concluída, Interrompida / parcial, Substituição ou Trabalho monitorado) e complete o {{Diário de bordo}}. Se quiser, marque **Criar novo evento a partir deste** para já agendar a continuação.',
      'Com o relato salvo, os cards da aula podem ir para {{Pronto}}.',
    ],
    print: { src: '/imagens/treinamento/09-mesa-da-aula.webp', w: 1120, h: 1120, legenda: 'Mesa da aula: aula em foco, missão resumida e o quadro.' },
    deuCerto: 'A aula fica {{Concluída}} e o progresso do desafio, em {{Execução do plano}}, aumenta.',
    seTravar: [
      ['O card não vai para Pronto', '{{Pronto}} só libera depois do relato da aula. Toque em [[Registrar e concluir aula]] primeiro.'],
      ['Os cards não se movem', 'A aula ainda não foi registrada ou não está em execução. Organize em aulas e toque em [[Marcar aula em execução]].'],
    ],
  },
  {
    id: 'acompanhar-desafio',
    parte: 'desafio',
    publico: 'todos',
    titulo: 'Acompanhar o desafio',
    paraQue: 'Ver de uma vez o que já foi feito, o que falta e quando são as próximas aulas.',
    caminho: ['Mesa do Inovador', 'seu desafio'],
    passos: [
      'Na {{Mesa do Desafio}}, os cards ficam resumidos. Toque em [[Ver detalhes]] para ler o card completo.',
      'Toque numa aula da lista para destacar só os cards dela no quadro. Toque de novo para voltar a ver todos.',
      'Na {{Mesa do Inovador}}, o {{Grafo do período}} mostra as aulas de cada desafio em sequência, semana a semana. Toque num cartão para ver ou editar a aula.',
    ],
    print: { src: '/imagens/treinamento/10-grafo.webp', w: 1150, h: 565, legenda: 'Grafo do período: cada desafio é uma sequência de aulas.' },
    deuCerto: 'Você sabe, sem abrir aula por aula, quantas faltam e quais cards estão em andamento.',
    seTravar: [['O grafo diz “N fora desta vista”', 'Há aulas em outro mês. Use as setas ‹ › ao lado de {{Semana}} / {{Mês}}.']],
  },
]

export const AJUDA_NINA =
  'Ainda travou? Entre na Mesa, toque em [[Assistente]] no canto inferior direito e escolha {{Preciso de ajuda}}. A sua mensagem chega à equipe inove4us, e a resposta aparece no topo da Mesa.'
