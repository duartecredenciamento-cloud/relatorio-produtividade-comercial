const assert = require("node:assert/strict");
const metrics = require("../assets/dashboard-metrics.js");
assert.equal(metrics.pct(0, 0), 0);
assert.equal(metrics.inactive({status:"Aguardando edital"}), true);
assert.equal(metrics.inactive({status:"Aguardando editais"}), true);
assert.equal(metrics.inactive({status:"DESCREDENCIADO"}), true);
assert.deepEqual(metrics.processSummary([]), {total:0,active:0,inactive:0,completed:0,inProgress:0,overdue:0,activeRate:0,completedRate:0,inProgressRate:0,inactiveRate:0,pendingRate:0,pendingDenominator:0});
const rows=[
 {status:"CONCLUÍDO",pendingClass:"",owner:"Ana",client:"C1"},
 {status:"EM NEGOCIAÇÃO",pendingClass:"META PENDENTE — LARANJA",owner:"Ana",client:"C2"},
 {status:"NÃO SE APLICA",pendingClass:"",owner:"Ana",client:"C3"},
 {status:"EM NEGOCIAÇÃO",pendingClass:"",owner:"Bruno",client:"C4"}
];
const s=metrics.processSummary(rows);
assert.deepEqual([s.total,s.active,s.inactive,s.completed,s.inProgress,s.overdue],[4,3,1,1,2,1]);
assert.deepEqual([s.completedRate,s.inProgressRate,s.inactiveRate,s.pendingRate],[33.3,66.7,25,50]);
assert.equal(metrics.processSummary([{status:"CONCLUÍDO",pendingClass:"META PENDENTE — VERMELHA"}]).overdue,0);
assert.equal(metrics.processSummary([{status:"NÃO SE APLICA",pendingClass:"META PENDENTE — VERMELHA"}]).overdue,0);
const owners=metrics.ownerSummary(rows);
assert.deepEqual(owners.map(x=>[x.name,x.processes,x.completed,x.inProgress,x.pending,x.completionRate,x.pendingRate]),[["Ana",3,1,1,1,50,100],["Bruno",1,0,1,0,0,0]]);
const dataset=[
 {client:"C1",status:"EM NEGOCIAÇÃO",owner:"Ana",service:"REAJUSTE",supervisor:"ABRAÃO",lastContact:"2026-01-10"},
 {client:"C2",status:"CONCLUÍDO",owner:"Bruno",service:"REAJUSTE",supervisor:"BETHANIA",lastContact:"2026-02-10"},
 {client:"C3",status:"EM NEGOCIAÇÃO",owner:"Ana",service:"EXTENSÃO",supervisor:"ABRAÃO",lastContact:"2026-04-01"},
 {client:"C4",status:"EM NEGOCIAÇÃO",owner:"Ana",service:"REAJUSTE",supervisor:"",lastContact:null}
];
assert.deepEqual(metrics.filterProcesses(dataset,{multi:{owner:["Ana","Bruno"],service:["REAJUSTE"],supervisor:["ABRAÃO"]}}).map(x=>x.client),["C1"]);
assert.deepEqual(metrics.filterProcesses(dataset,{multi:{client:["C1","C3"],service:["REAJUSTE","EXTENSÃO"]}}).map(x=>x.client),["C1","C3"]);
assert.deepEqual(metrics.filterProcesses(dataset,{multi:{client:["C1"],owner:["Bruno"]}}),[]);
assert.deepEqual(metrics.filterProcesses(dataset,{timeline:{mode:"month",values:["2026-01","2026-02"]}}).map(x=>x.client),["C1","C2"]);
assert.deepEqual(metrics.filterProcesses(dataset,{timeline:{mode:"quarter",values:["2026-Q2"]}}).map(x=>x.client),["C3"]);
assert.deepEqual(metrics.filterProcesses(dataset,{timeline:{mode:"year",values:["2026"]}}).map(x=>x.client),["C1","C2","C3"]);
assert.deepEqual(metrics.filterProcesses(dataset,{timeline:{mode:"day",start:"2026-02-01",end:"2026-04-01"}}).map(x=>x.client),["C2","C3"]);
assert.deepEqual(metrics.filterProcesses(dataset,{timeline:{mode:"day",values:["2026-01-10"]}}).map(x=>x.client),["C1"]);
console.log("Resumo, combinações de filtros e modos da linha do tempo validados, inclusive denominadores zero.");
