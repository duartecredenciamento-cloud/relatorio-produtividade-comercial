# Duarte · Relatório de Produtividade Comercial

O painel operacional mantém uma única tela (`/painelgeral.html`) para Resumo, Credenciamento, Reajuste, Extensão, Aproximação, Produtividade, Metas pendentes, Alertas e Detalhamento. O login permanece separado em `/login.html`. As áreas **Dashboard Geral** e **Painel Admin** são integradas à navegação do painel e exclusivas para administradores.

## Execução e configuração

Instale Python 3.11+ e as dependências de `requirements.txt`. Configure `DASHBOARD_USER` e `DASHBOARD_PASSWORD` como variáveis privadas do serviço e execute `python app_server.py`. A conta definida por `DASHBOARD_USER` é o administrador inicial e permanece gerenciada pelas variáveis privadas (não é criada nem recebe senha padrão pelo código).

No Railway, o servidor utiliza `PORT` e escuta em `0.0.0.0`. Configurações de dados: `MATRICES_DIR`, `APPDATA_DIR` e `RESPONSIBLES_FILE`. A integração opcional de matrizes via Google Drive permanece disponível pelas variáveis `GOOGLE_DRIVE_FOLDER_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` e `DRIVE_SYNC_SECONDS`.

## Perfis e administração

Existem dois perfis:
- **Admin**: acesso às áreas administrativas, gerenciamento de usuários, logs, dashboard executivo e substituição do cadastro oficial.
- **Visualizador**: acesso às áreas operacionais autorizadas, sem acesso às áreas administrativas ou APIs de administração.

Novas contas registradas por convite começam como Visualizador. O Admin também pode criar contas pelo Painel Admin. A criação e o reset emitem um token aleatório de uso único, com validade de 30 minutos. O usuário deve acessar `/reset-senha.html`, informar usuário, token e senha nova (mínimo de 12 caracteres). O token não é gravado em texto aberto. O reset revoga sessões anteriores. O administrador inicial do Railway tem sua senha gerenciada pelas variáveis privadas e não pode ser redefinido pelo painel.

As contas, sessões de reset e logs são mantidos em `APPDATA_DIR`. Garanta que esse diretório seja persistente no ambiente de produção e protegido com permissões restritas. Os logs não armazenam senhas ou tokens.

## Cadastro oficial de clientes e responsáveis

A planilha oficial incluída neste pacote é `dados/clientes_credenciamento_responsaveis.xlsx`, com 33 linhas na aba **Clientes e responsáveis** e uma lista de prioridades na aba `Planilha1`. A aplicação continua lendo o caminho configurado por `RESPONSIBLES_FILE` ou `config.json`. Para usar o cadastro incluído, mantenha `RESPONSIBLES_FILE` sem sobrescrever o caminho padrão `dados/clientes_credenciamento_responsaveis.xlsx`.

O Painel Admin permite substituir a planilha por `.xlsx` de até 5 MB. O servidor verifica a estrutura, colunas obrigatórias, linhas válidas e conflitos de responsável antes de substituir o arquivo ativo. Em falha, a versão anterior é preservada. A atualização fica registrada na auditoria. A associação é determinística: aliases explicitamente cadastrados e igualdade normalizada são aceitos; associações ambíguas permanecem para revisão. As regras globais `TODOS OS CLIENTES` para CREDENCIAMENTO e META CREDENCIAMENTO continuam suportadas, assim como mapeamentos específicos por cliente.

**Limitação do pacote:** as matrizes operacionais não foram incluídas, por conterem dados reais. Portanto, o número de processos que serão associados e os responsáveis não identificados em produção só podem ser confirmados após a aplicação ler as matrizes disponíveis no ambiente configurado.

## Filtros e desempenho

Os filtros globais permanecem compartilhados entre os módulos. O endpoint do Dashboard Geral aceita múltiplos valores por campo (alternativas dentro do mesmo campo) e combina os campos diferentes. O painel continua carregando os dados operacionais uma vez por sessão e alternando as áreas sem recarregar a página.

## Testes e limites da entrega

Execute `python -m pytest -q` e `node --check assets/app.js`, `node --check assets/admin.js` e `node --check assets/reset-password.js`. Os testes automatizados cobrem autenticação, perfis, bloqueio, reset de senha, logs, upload da planilha, regras de associação e cálculos/filtros do dashboard.

Não houve deploy, push, migração de banco ou alteração remota. A validação de Railway, matrizes de produção e renderização real em navegadores/dispositivos não foi possível neste ambiente.
