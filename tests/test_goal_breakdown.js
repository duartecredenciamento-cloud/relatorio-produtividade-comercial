const assert = require("node:assert/strict");
const m = require("../assets/dashboard-metrics.js");

const isoDay = offset => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const rows = [
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", priority: "P1", lastContact: isoDay(-2) },
  { owner: "Ana", client: "Clínica Alfa", status: "Em andamento", priority: "P2", lastContact: isoDay(-7) },
  { owner: "Ana", client: "Clínica Beta", status: "Não se aplica", priority: "P3", lastContact: isoDay(-8) },
  { owner: "Bia", client: "Clínica Beta", status: "Realizado", priority: "P4", lastContact: isoDay(3) },
  { owner: "Bia", client: "Clínica Beta", status: "Cliente sem interesse", priority: "P5", lastContact: "" },
  { owner: "", client: "", status: "Em andamento", lastContact: "2026-02-30" },
];

const owners = m.goalBreakdown(rows, "owner");
assert.deepEqual(owners.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Ana", 3, 2, 1, 66.7, 33.3],
  ["Bia", 1, 1, 0, 100, 0],
]);
const clients = m.goalBreakdown(rows, "client");
assert.deepEqual(clients.map(({ name, total, completed, pending, completedRate, pendingRate }) =>
  [name, total, completed, pending, completedRate, pendingRate]), [
  ["Clínica Alfa", 2, 2, 0, 100, 0],
  ["Clínica Beta", 2, 1, 1, 50, 50],
]);
assert.deepEqual(m.metaSummary(rows), { total: 4, realized: 3, pending: 1, realizedRate: 75, pendingRate: 25 });
assert.equal(m.goalRealized({ lastContact: isoDay(-7), status: "Em andamento" }), true);
assert.equal(m.goalRealized({ lastContact: isoDay(1), status: "Não se aplica" }), true);
assert.equal(m.goalPending({ lastContact: isoDay(-8), status: "Concluído" }), true);
assert.equal(m.hasGoalDate({ lastContact: "" }), false);
assert.equal(m.hasGoalDate({ lastContact: "2026-02-30" }), false);
assert.deepEqual(m.metaSummary([{ lastContact: "" }, { lastContact: "2026-02-30" }]), { total: 0, realized: 0, pending: 0, realizedRate: 0, pendingRate: 0 });
assert.equal(m.pct(0, 0), 0);
assert.equal(owners.some(row => row.name === "Responsável não identificado"), false);
assert.equal(clients.some(row => row.name === "Cliente não informado"), false);
console.log("Metas por data, grupos, ausência de data e denominador zero validados.");
