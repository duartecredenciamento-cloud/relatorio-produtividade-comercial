const assert=require("node:assert/strict"),fs=require("node:fs");
const html=fs.readFileSync("painelgeral.html","utf8"),app=fs.readFileSync("assets/app.js","utf8");
assert.match(html,/<title>Duarte · Produtividade Comercial/);assert.doesNotMatch(html,/href="[^"]*\.html/);
for(const view of ["resumo","credenciamento","reajuste","extensao","aproximacao","produtividade","pendentes","alertas","processos","dashboard-geral","painel-admin"])assert.match(html,new RegExp(`id="view-${view}"`));
assert.match(html,/data-multi-filter="client"/);assert.match(html,/id="rosterFile"/);assert.match(html,/v=20261203\.2/);assert.match(html,/data-admin-only hidden data-export-panel/);
assert.match(app,/renderCredenciamento\(rows,visualFilter\):DuarteCharts\.renderOperational\(rows,key,visualFilter\)/);assert.match(app,/Registros sem data de último contato não entram no total de metas/);assert.match(app,/data-export-table-key/);assert.match(app,/goalBreakdownHtml\(rows,m,`service-\$\{key\}`\)/);assert.match(app,/snapshot-v2/);console.log("Painel único, regra de metas, exportações Admin, versões e tabelas operacionais conferidos.");
