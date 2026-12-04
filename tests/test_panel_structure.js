const assert=require("node:assert/strict"),fs=require("node:fs");
const html=fs.readFileSync("painelgeral.html","utf8"),app=fs.readFileSync("assets/app.js","utf8"),admin=fs.readFileSync("assets/admin.js","utf8"),css=fs.readFileSync("assets/app.css","utf8");
assert.match(html,/<title>Duarte · Produtividade Comercial/);assert.doesNotMatch(html,/href="[^"]*\.html/);
for(const view of ["resumo","credenciamento","reajuste","extensao","aproximacao","produtividade","pendentes","alertas","processos","dashboard-geral","painel-admin"])assert.match(html,new RegExp(`id="view-${view}"`));
assert.match(html,/data-multi-filter="client"/);assert.match(html,/id="rosterFile"/);assert.match(html,/v=20261204\.3/);assert.match(html,/data-admin-only hidden/);
assert.match(app,/renderCredenciamento\(rows,visualFilter\):DuarteCharts\.renderOperational\(rows,key,visualFilter\)/);assert.match(app,/Registros sem data de último contato não entram no total/);assert.match(app,/ensureTableExportButtons/);assert.match(app,/data-export-table-key/);assert.match(app,/goalBreakdownHtml\(rows,m,`service-\$\{key\}`\)/);assert.match(app,/snapshot-v2/);
assert.match(admin,/const goalRows=procs\.filter\(p=>contactStamp\(p\)!==null\)/);assert.match(admin,/METAS PENDENTES/);
assert.match(css,/#view-resumo #goalBreakdowns \.goal-breakdown-grid\{width:100%;max-width:none\}/);
console.log("Painel, regra das metas, exportações Admin, versão dos recursos e largura preservada conferidos.");
