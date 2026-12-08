# Atualização: carteira individual por operador

## O que muda

- Cada conta provisionada recebe o escopo do responsável indicado na planilha oficial; os registros são filtrados no servidor antes de montar os indicadores e as opções de filtro.
- Conta sem associação de responsável não recebe dados do painel.
- As novas contas são `Visualizador` e precisam trocar a senha temporária no primeiro acesso.
- O cadastro cria usuários de login a partir dos nomes oficiais. Os nomes de usuário são formados sem acentos ou espaços; a tela Admin mostra a correspondência após o cadastro.
- Uma conta que já exista com o mesmo usuário não tem a senha substituída. Conflitos de vínculo são informados para revisão.
- A senha temporária não está escrita no código ou no pacote: o administrador a informa no formulário protegido do Painel Admin, e o servidor guarda somente o hash.

## Como aplicar

1. Extraia o pacote sobre a versão correspondente do projeto, preservando os caminhos das pastas.
2. Publique a atualização no ambiente do sistema.
3. Entre no Painel Admin. Se a planilha ativa no ambiente ainda não for a cópia atualizada incluída neste pacote, carregue a planilha oficial na seção **Cadastro de clientes e responsáveis**.
4. Na seção **Cadastrar operadores da planilha**, informe a senha temporária acordada e selecione **Criar contas da planilha**. A tela lista os usuários criados, os já vinculados e eventuais conflitos.
5. Envie a cada operador o seu nome de usuário e a senha temporária por um canal apropriado. No primeiro login, a troca da senha é obrigatória antes de abrir o painel.

Mantenha `APPDATA_DIR` em armazenamento persistente no Railway: o cadastro de contas fica nesse diretório. A planilha carregada pelo Admin também precisa permanecer acessível no caminho ativo configurado em `RESPONSIBLES_FILE`.

## Arquivos incluídos

- `app_server.py`
- `assets/admin.js`
- `assets/app.js`
- `assets/first-access.js`
- `primeiro-acesso.html`
- `dados/clientes_credenciamento_responsaveis.xlsx`
- `tests/test_auth.py`
- `tests/test_rules.py`

## Validação

Os testes de autenticação/escopo e de regras da planilha passaram (9 em cada grupo), assim como as verificações de sintaxe. Na suíte completa, resta um erro anterior e não relacionado a esta mudança: `test_profile.py` espera `_PROFILE_FILE`, que não existe na versão do servidor enviada.
