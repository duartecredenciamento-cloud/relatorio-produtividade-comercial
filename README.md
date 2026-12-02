# Duarte · Relatório de Produtividade Comercial

Aplicação web em Python com painel HTML/CSS/JavaScript, abas operacionais, filtros combinados, resumos de produtividade, revisão de marcações, supervisão persistida e sincronização opcional de matrizes `.xlsm` do Google Drive.

## Endereços e autenticação

- `/` encaminha para `/login.html` sem sessão válida e para `/resumo.html` com sessão válida.
- `/login.html` é a tela de acesso e cadastro por convite.
- Cada módulo possui página protegida própria: `/resumo.html`, `/credenciamento.html`, `/reajuste.html`, `/extensao.html`, `/aproximacao.html`, `/produtividade.html`, `/pendentes.html`, `/alertas.html` e `/processos.html`.
- `/painelgeral.html` permanece como endereço legado compatível e renderiza o resumo. Todas as páginas dos módulos e APIs com dados exigem sessão válida no servidor.
- Login e cadastro levam a `/resumo.html`. `/painelgeral.html` continua funcionando como endereço antigo. O menu navega entre as páginas independentes, e **Sair** invalida a sessão no servidor.
- As sessões usam token aleatório em cookie `HttpOnly`, `SameSite=Strict` e `Secure` quando executado com `PORT` (Railway) ou quando HTTPS é indicado pelo proxy. A validade é de 8 horas.
- O login administrativo vem exclusivamente de `DASHBOARD_USER` e `DASHBOARD_PASSWORD`. Contas criadas armazenam apenas hash PBKDF2 com salt aleatório no `APPDATA_DIR`.
- O cadastro só aceita convite fornecido por `DASHBOARD_INVITE_CODE`; sem essa variável, fica fechado. O código não é enviado à interface pelo servidor.

## Configuração no Railway

Monte um volume persistente em `/data` e configure as variáveis privadas no serviço. As variáveis aceitas são:

- `PORT`: porta fornecida pelo Railway; o servidor escuta em `0.0.0.0` quando essa variável existe.
- `REQUIRE_AUTH`: a autenticação deste pacote é sempre obrigatória no servidor; não defina esta variável como forma de desativar a proteção.
- `DASHBOARD_USER` e `DASHBOARD_PASSWORD`: credenciais administrativas fortes, definidas por você.
- `DASHBOARD_INVITE_CODE`: código longo e aleatório para autorizar novos cadastros; opcional, mas obrigatório para abrir o cadastro.
- `MATRICES_DIR`: pasta persistente das matrizes, por exemplo `/data/matrizes`.
- `APPDATA_DIR`: pasta persistente de contas, estado da integração, metas e revisões, por exemplo `/data/appdata`.
- `RESPONSIBLES_FILE`: caminho do cadastro oficial de responsáveis, por exemplo `/data/clientes_credenciamento_responsaveis.xlsx`; mantenha o arquivo no armazenamento privado e não no Git. Se o painel mostrar “Cadastro oficial indisponível” ou zero responsáveis identificados, verifique se o Excel está nesse caminho e se a variável aponta para ele; sem o cadastro, os nomes não podem ser carregados.
- `GOOGLE_DRIVE_FOLDER_ID`: ID da pasta oficial do Drive **NOVA MATRIZ CREDENCIAMENTO**.
- `GOOGLE_SERVICE_ACCOUNT_JSON`: conteúdo JSON da conta de serviço fornecido como variável privada, nunca como arquivo no repositório.
- `DRIVE_SYNC_SECONDS`: intervalo mínimo de sincronização do Drive em segundos; o padrão implementado é 900 segundos quando não definido (mínimo aceito: 60).

Compartilhe a pasta oficial do Drive com a conta de serviço com permissão de leitura. Se as duas variáveis do Drive não estiverem configuradas, a aplicação usa apenas os arquivos já disponíveis no diretório de matrizes. O ciclo de leitura local mantém o intervalo padrão existente de 60 segundos e usa cache para não reabrir matrizes inalteradas.

O volume persistente preserva `accounts.json`, `supervisoes_manuais.csv`, `marcacoes_manuais.csv` e o estado da sincronização. A supervisão usa uma chave normalizada de cliente compartilhada entre os serviços e não requer migração de banco de dados. Nenhum valor de segredo vem preenchido neste pacote.

## Execução local

Instale Python 3.11 ou superior, execute `pip install -r requirements.txt` e inicie com `python app_server.py`. Para o primeiro acesso local, configure `DASHBOARD_USER` e `DASHBOARD_PASSWORD` no ambiente. O script `iniciar.ps1` também solicita credenciais e caminhos locais sem embutir senhas.

## Filtros, resumos e supervisão

Responsável, status, supervisão, prioridade, categoria e serviço aceitam várias opções por campo: marque e confirme em **OK**, ou descarte em **Cancelar**. Campos diferentes são combinados; cada valor aplicado pode ser removido individualmente, e a limpeza geral permanece disponível. A linha do tempo usa a coluna **último contato** do fluxo operacional e oferece intervalo por dias e seleção por mês, trimestre e ano. Registros sem último contato não entram em um período aplicado.

Os resumos respeitam o recorte atual. A meta realizada segue a definição confirmada nesta conversa: status de processo concluído; pendentes por prazo são a parte em atraso dos processos ativos ainda em andamento. Concluídos e em andamento são percentuais do total ativo; inativos são percentuais do total considerado. Pendências percentuais consideram ativos não concluídos e mantêm a regra de prazo pelo último contato. Supervisões **ABRAÃO**, **BETHANIA**, **CRISTIANE** e **OPERAÇÃO** são persistidas em `APPDATA_DIR/supervisoes_manuais.csv` e compartilhadas entre serviços pela chave normalizada do cliente.

A funcionalidade **Meta Manual**, seu armazenamento, cálculos exclusivos e endpoint foram removidos. As revisões manuais de marcação permanecem independentes da cor do status.

## Gráficos do credenciamento

Abra `/credenciamento.html` (ou use a navegação lateral em qualquer página). A área de gráficos aparece logo abaixo dos indicadores do módulo e inclui o gráfico de fluxo operacional, “Aguardando contrato × cliente” e “Em negociação × cliente”; as fatias, legendas e barras são clicáveis e aplicam filtros removíveis pela barra global.

As categorias de fluxo seguem os status lidos das matrizes: inativos conforme a lista de estados já usada pelo sistema; credenciados conforme a classificação de concluídos; finalizando para “aguardando contrato” ou “implantação”; demais ativos não concluídos como “não finalizando”. Os gráficos são recalculados no recorte atual e não usam os totais estáticos da captura da planilha.

A planilha histórica anexada contém seis gráficos: quatro ligados ao Credenciamento (fluxo, clientes aguardando contrato e clientes em negociação) e dois ligados à aba “METAS TOTAL” (média de metas por dia e metas × realizadas × pendentes). Os quatro gráficos de Credenciamento são reproduzidos com os registros atuais e respeitam os filtros; os grupos inativos aparecem por último. Nos demais módulos, a distribuição por status apresenta quantidade e percentual. Os dois gráficos de metas não foram simulados: a série por dia, os alvos e as fórmulas dependem de intervalos e valores históricos que não existem nas matrizes operacionais atuais.

## Responsáveis

A associação usa o cadastro oficial de clientes, responsáveis e prioridades, normaliza acentos e espaços e aceita apenas nome exato ou uma correspondência única pelo nome oficial completo como frase (por exemplo, nome oficial seguido de uma filial na matriz). Não usa distância textual nem aproximações ambíguas. A apresentação conserva a grafia do cadastro e não completa sobrenomes. Registros sem correspondência segura permanecem como **Responsável não identificado** e vão para revisão. O cadastro real foi excluído do pacote por conter dados pessoais; configure `RESPONSIBLES_FILE` com a fonte oficial em armazenamento privado.

Na amostra anexada, a releitura de **27 matrizes** encontrou **14.335 registros brutos**; a deduplicação pelos campos-chave manteve **14.026** e removeu **309 duplicatas nessa chave**. Com o cadastro anexado e as correspondências únicas pelo nome oficial, **11.454** registros receberam responsável e **2.572** continuam sem correspondência segura. O cadastro contém oito nomes curtos e não completamos sobrenomes. A captura atual da produção indica que o cadastro oficial não foi carregado: a aplicação mostra zero responsáveis identificados e os registros sem atribuição. No Railway, configure `RESPONSIBLES_FILE` para o arquivo Excel oficial em armazenamento privado e solicite nova leitura; o ZIP não contém esse cadastro por conter dados pessoais, e nenhuma alteração foi feita no Railway.

## Regras de prazo mantidas

As matrizes exibem o semáforo como formatação condicional nas colunas de **ÚLTIMO CONTATO** de cada serviço, com limites móveis de 7 e 10 dias. O cálculo agora usa essa data diretamente: até 7 dias fica no prazo; 8–10 dias é laranja; acima de 10 dias é vermelho; data ausente fica identificada para revisão. A lista de pendências considera somente processos ativos e não concluídos; a revisão manual não bloqueia nem cria a contagem de atraso. Conforme confirmação do usuário, status de processo concluído conta como meta realizada. Os gráficos históricos de metas não foram projetados como resultados atuais porque suas séries não existem nas matrizes operacionais correntes.

## Testes

Com as dependências instaladas, execute `python -m unittest discover -s tests -v`, `node tests/test_charts.js` e `node tests/test_dashboard_metrics.js`. Os testes usam dados sintéticos e não precisam de matrizes reais, credenciais Google ou publicação.

## Proteção de dados

Não inclua planilhas reais, arquivos `.xlsm`, `.xlsx`, `.xls`, logs, `.env`, senhas, contas de serviço ou caches no Git ou no pacote. O `.gitignore` e o `.dockerignore` excluem essas categorias; confira o estado do repositório antes de qualquer commit. Esta entrega não publica no Railway nem envia alterações ao GitHub.
