const assert = require("node:assert/strict");
const m = require("../assets/dashboard-metrics.js");

const rows = [
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", lastContact: "2026-11-20", pendingClass: "" },
  { owner: "Ana", client: "Clínica Alfa", status: "Em andamento", lastContact: "2026-11-01", pendingClass: "META PENDENTE — VERMELHA" },
  { owner: "Ana", client: "Clínica Beta", status: "Em andamento", lastContact: "2026-11-28", pendingClass: "" },
  { owner: "Bia", client: "Clínica Beta", status: "Realizado", lastContact: "2026-11-25", pendingClass: "" },
  { owner: "Bia", client: "Clínica Beta", status: "Cliente sem interesse", lastContact: "2026-11-25", pendingClass: "" },
  { owner: "", client: "", status: "Em andamento", lastContact: "", pendingClass: "META PENDENTE — DATA NÃO INFORMADA" },
];

const owners = m.goalBreakdown(rows, "owner");
assert.deepEqual(owners.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Ana", 3, 1, 1, 33.3, 33.3],
  ["Bia", 1, 1, 0, 100, 0],
]);
const clients = m.goalBreakdown(rows, "client");
assert.deepEqual(clients.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Clínica Alfa", 2, 1, 1, 50, 50],
  ["Clínica Beta", 2, 1, 0, 50, 0],
]);
assert.equal(m.pct(0, 0), 0);
assert.equal(owners.some(row => row.name === "Responsável não identificado"), false);
assert.equal(clients.some(row => row.name === "Cliente não informado"), false);
console.log("Cálculo de metas por responsável e cliente aprovado.");
