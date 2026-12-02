# Duarte · Produtividade Comercial

Módulos HTML próprios: `/resumo.html`, `/credenciamento.html`, `/reajuste.html`, `/extensao.html`, `/aproximacao.html`, `/produtividade.html`, `/pendentes.html`, `/alertas.html` e `/processos.html`. `/painelgeral.html` permanece como legado.

## Execução e configuração

Instale Python 3.11+, instale `requirements.txt`, configure `DASHBOARD_USER` e `DASHBOARD_PASSWORD` em variáveis privadas e inicie com `python app_server.py`. No Railway, a aplicação usa `PORT` e escuta em `0.0.0.0`. Para dados: `MATRICES_DIR`, `APPDATA_DIR`, `RESPONSIBLES_FILE`, `GOOGLE_DRIVE_FOLDER_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` e `DRIVE_SYNC_SECONDS`. Não coloque segredos ou arquivos operacionais no repositório.

## Filtro e navegação

O filtro global Cliente é múltiplo, aplica em OK e combina alternativas no mesmo campo com filtros diferentes. As opções vêm das matrizes carregadas. Para abrir páginas seguintes sem esperar recarregar os dados, o navegador guarda temporariamente uma cópia do painel na sessão, exibe-a de imediato e confere `/api/health`; se o servidor tiver dados mais recentes, busca o novo snapshot. O cache é apagado ao sair. Recursos estáticos têm cache privado de uma hora; páginas e APIs continuam sem cache.

Sem migração de banco nesta atualização. O pacote não inclui matrizes reais, cadastro de responsáveis, credenciais, logs ou caches. Testes: `python -m unittest discover -s tests -v`, `node tests/test_charts.js`, `node tests/test_client_filter.js`. Integração ao vivo com Drive/Railway depende das credenciais de implantação.
