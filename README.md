# Duarte · Produtividade Comercial

O painel operacional usa uma única tela (`/painelgeral.html`) para Resumo, Credenciamento, Reajuste, Extensão, Aproximação, Produtividade, Metas pendentes, Alertas e Detalhamento. A navegação troca de módulo dentro da mesma página, sem recarregar nem buscar novamente os dados. O login permanece separado em `/login.html`; endereços antigos dos módulos redirecionam para a área correspondente no painel.

## Execução e configuração

Instale Python 3.11+, dependências de `requirements.txt`, defina `DASHBOARD_USER` e `DASHBOARD_PASSWORD` em variáveis privadas e execute `python app_server.py`. No Railway, o servidor usa `PORT` e escuta em `0.0.0.0`. Configurações de dados: `MATRICES_DIR`, `APPDATA_DIR`, `RESPONSIBLES_FILE`, `GOOGLE_DRIVE_FOLDER_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` e `DRIVE_SYNC_SECONDS`. Não inclua segredos ou arquivos operacionais no repositório.

## Filtros e desempenho

Os filtros globais, inclusive Cliente, ficam na barra compartilhada e permanecem ao alternar entre módulos. A seleção múltipla só é aplicada ao confirmar em OK e combina campos distintos. O recorte também atualiza os indicadores e alertas de qualidade do Resumo e da área de Alertas. Os dados são carregados uma vez por sessão do painel; as áreas são renderizadas localmente, enquanto atualizações do servidor continuam sendo verificadas em segundo plano.

Sem migração de banco. O pacote não inclui matrizes reais, cadastro de responsáveis, credenciais, logs ou caches. Testes: `python -m unittest discover -s tests -v`, `node tests/test_charts.js`, `node tests/test_client_filter.js`. A integração ao vivo com Drive/Railway depende das credenciais do ambiente publicado.
