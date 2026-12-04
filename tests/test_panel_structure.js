const assert=require("node:assert/strict"),fs=require("node:fs");
const html=fs.readFileSync("painelgeral.html","utf8"),app=fs.readFileSync("assets/app.js","utf8");
assert.match(html,/<title>Duarte · Produtividade Comercial/);assert.doesNotMatch(html,/href="[^"]*\.html/);
for(const view of ["resumo","credenciamento","reajuste","extensao","aproximacao","produtividade","pendentes","alertas","processos","dashboard-geral","painel-admin"])assert.match(html,new RegExp(`id="view-${view}"`));
assert.match(html,/data-multi-filter="client"/);assert.match(html,/id="rosterFile"/);assert.match(html,/v=20261204\.1/);
assert.match(app,/renderCredenciamento\(rows,visualFilter\):DuarteCharts\.renderOperational\(rows,key,visualFilter\)/);assert.match(app,/goalBreakdownHtml\(rows,g,`service-\$\{key\}`\)/);assert.match(app,/goalSummary\(rows,data\.referenceDate\)/);assert.match(app,/snapshot-v2/);console.log("Painel único, atualização de cadastro, versões e regras de metas conferidos.");
