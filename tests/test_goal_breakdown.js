const assert = require("node:assert/strict");
const m = require("../assets/dashboard-metrics.js");
const referenceDate = "2026-12-04";

// Status, prioridade e operador não definem nem removem metas.
const rows = [
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", priority: "X", operator: "Operadora", lastContact: "2026-12-04" },
  { owner: "Ana", client: "Clínica Alfa", status: "Não se aplica", priority: "Y", operator: "Outro", lastContact: "2026-11-27" },
  { owner: "Ana", client: "Clínica Beta", status: "Concluído", priority: "Z", operator: "Operadora", lastContact: "2026-11-26" },
  { owner: "Ana", client: "Clínica Beta", status: "Em andamento", lastContact: "" },
  { owner: "Ana", client: "Clínica Beta", status: "Em andamento", lastContact: "data inválida" },
  { owner: "Bia", client: "Clínica Beta", status: "Cliente sem interesse", priority: "P", lastContact: "2026-11-25" },
  { owner: "Bia", client: "Clínica Beta", status: "", priority: "Q", lastContact: "2026-12-01" },
  { owner: "", client: "Clínica Gama", status: "Não se aplica", lastContact: "2026-11-20" },
];

const owners = m.goalBreakdown(rows, "owner", referenceDate);
assert.deepEqual(owners.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Ana", 3, 2, 1, 66.7, 33.3],
  ["Bia", 2, 1, 1, 50, 50],
  ["Responsável não identificado", 1, 0, 1, 0, 100],
]);
const clients = m.goalBreakdown(rows, "client", referenceDate);
assert.deepEqual(clients.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Clínica Beta", 3, 1, 2, 33.3, 66.7],
  ["Clínica Alfa", 2, 2, 0, 100, 0],
  ["Clínica Gama", 1, 0, 1, 0, 100],
]);
assert.deepEqual(m.goalSummary(rows, referenceDate), { total: 6, completed: 3, pending: 3, completedRate: 50, pendingRate: 50 });
assert.deepEqual(m.goalSummary(rows, "2026-12-04T14:00:00-03:00"), { total: 6, completed: 3, pending: 3, completedRate: 50, pendingRate: 50 });
assert.equal(m.isGoalPending(rows[2], referenceDate), true); // 8 dias
assert.equal(m.isGoalCompleted(rows[1], referenceDate), true); // exatamente 7 dias, independente do status
assert.equal(m.isGoal(rows[3]), false); // sem data
assert.equal(m.isGoal(rows[4]), false); // data inválida
assert.equal(m.pct(0, 0), 0);
assert.equal(m.processSummary(rows).total, rows.length); // processos contam todas as linhas
console.log("Metas por data e distribuição por cliente/responsável validadas.");
