const assert = require("node:assert/strict");
const m = require("../assets/dashboard-metrics.js");

const rows = [
  { owner: "Ana", client: "Clínica Alfa", status: "Concluído", pendingClass: "" },
  { owner: "Ana", client: "Clínica Alfa", status: "Em andamento", pendingClass: "META PENDENTE — VERMELHA" },
  { owner: "Ana", client: "Clínica Beta", status: "Em andamento", pendingClass: "" },
  { owner: "Bia", client: "Clínica Beta", status: "Realizado", pendingClass: "" },
  { owner: "Bia", client: "Clínica Beta", status: "Cliente sem interesse", pendingClass: "" },
  { owner: "", client: "", status: "Em andamento", pendingClass: "META PENDENTE — DATA NÃO INFORMADA" },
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
assert.deepEqual(m.sortGoalBreakdown([
  {name:"Grupo A",total:10,completedRate:20,pendingRate:80},
  {name:"Grupo B",total:2,completedRate:100,pendingRate:0},
  {name:"Grupo C",total:8,completedRate:50,pendingRate:25},
],"completed","desc").map(x=>x.name),["Grupo B","Grupo C","Grupo A"]);
assert.deepEqual(m.sortGoalBreakdown([
  {name:"Grupo A",total:10,completedRate:20,pendingRate:80},
  {name:"Grupo B",total:2,completedRate:100,pendingRate:0},
  {name:"Grupo C",total:8,completedRate:50,pendingRate:25},
],"pending","desc").map(x=>x.name),["Grupo A","Grupo C","Grupo B"]);
assert.deepEqual(m.sortGoalBreakdown([
  {name:"Grupo A",total:10,completedRate:20,pendingRate:80},
  {name:"Grupo B",total:2,completedRate:100,pendingRate:0},
],"completed","asc").map(x=>x.name),["Grupo A","Grupo B"]);
console.log("Cálculo e ordenação percentual das metas por responsável e cliente aprovados.");
