const assert = require("node:assert/strict");
const m = require("../assets/dashboard-metrics.js");

const rows = [
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", pendingClass: "", lastContact: "2026-11-20" },
  { owner: "Ana", client: "Clínica Alfa", status: "Em andamento", pendingClass: "META PENDENTE — VERMELHA", lastContact: "2026-11-10" },
  { owner: "Ana", client: "Clínica Beta", status: "Em andamento", pendingClass: "", lastContact: "2026-11-28" },
  { owner: "Bia", client: "Clínica Beta", status: "Realizado", pendingClass: "", lastContact: "2026-11-25" },
  { owner: "Bia", client: "Clínica Beta", status: "Cliente sem interesse", pendingClass: "", lastContact: "2026-11-27" },
  { owner: "", client: "", status: "Em andamento", pendingClass: "META PENDENTE — VERMELHA", lastContact: "2026-11-21" },
  // Mesmo status, inclusive concluído, não entra nos quadros se a data estiver vazia.
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", pendingClass: "", lastContact: "" },
  { owner: "Bia", client: "Clínica Beta", status: "Em andamento", pendingClass: "META PENDENTE — DATA NÃO INFORMADA", lastContact: "  " },
  { owner: "Só sem data", client: "Cliente sem data", status: "Em andamento", pendingClass: "", lastContact: "" },
];

const owners = m.goalBreakdown(rows, "owner");
assert.deepEqual(owners.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Ana", 3, 1, 1, 33.3, 33.3],
  ["Bia", 1, 1, 0, 100, 0],
  ["Responsável não identificado", 1, 0, 1, 0, 100],
]);
const clients = m.goalBreakdown(rows, "client");
assert.deepEqual(clients.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Clínica Alfa", 2, 1, 1, 50, 50],
  ["Clínica Beta", 2, 1, 0, 50, 0],
  ["Cliente não informado", 1, 0, 1, 0, 100],
]);
assert.equal(m.pct(0, 0), 0);
console.log("Cálculo de metas por responsável e cliente aprovado.");
