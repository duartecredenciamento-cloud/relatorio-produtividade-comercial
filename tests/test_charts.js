const assert = require("node:assert/strict");
const { model, renderCredenciamento } = require("../assets/charts.js");

const processes = [
  { service: "CREDENCIAMENTO", client: "Cliente A", status: "AGUARDANDO CONTRATO" },
  { service: "CREDENCIAMENTO", client: "Cliente A", status: "AGUARDANDO CONTRATO - OPERADORA" },
  { service: "CREDENCIAMENTO", client: "Cliente B", status: "EM NEGOCIAÇÃO" },
  { service: "CREDENCIAMENTO", client: "Cliente C", status: "IMPLANTAÇÃO" },
  { service: "CREDENCIAMENTO", client: "Cliente D", status: "FINALIZADO" },
  { service: "CREDENCIAMENTO", client: "Cliente E", status: "Cliente sem interesse" },
  { service: "CREDENCIAMENTO", client: "Cliente F", status: "Aguardando editais" },
  { service: "CREDENCIAMENTO", client: "Cliente H", status: "Aguardando edital" },
  { service: "REAJUSTE", client: "Cliente G", status: "EM NEGOCIAÇÃO" }
];

const chart = model(processes);
assert.equal(chart.total, 8);
assert.deepEqual(chart.flow.map(item => [item.key, item.count]), [
  ["FINALIZANDO", 3],
  ["NAO FINALIZANDO", 1],
  ["CREDENCIADOS", 1],
  ["INATIVOS", 3]
]);
assert.deepEqual(chart.awaiting.map(item => [item.client, item.count]), [["Cliente A", 2]]);
assert.deepEqual(chart.negotiation.map(item => [item.client, item.count]), [["Cliente B", 1]]);
const html = renderCredenciamento(processes, { type: "client", value: "Cliente A" });
assert.match(html, /Fluxo operacional · Credenciamento/);
assert.match(html, /Aguardando contrato × cliente/);
assert.match(html, /Em negociação × cliente/);
assert.match(html, /data-filter-value="Cliente A"/);
assert.match(html, /aria-pressed="true"/);
console.log("Gráficos de credenciamento validados com dados sintéticos.");
