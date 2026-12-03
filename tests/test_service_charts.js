const assert=require("node:assert/strict");const c=require("../assets/charts.js");
const rows=[
 {service:"REAJUSTE",client:"A",status:"FINALIZANDO"},{service:"REAJUSTE",client:"B",status:"AGUARDANDO ADT/ASSINATURA"},{service:"REAJUSTE",client:"C",status:"EM NEGOCIAÇÃO"},
 {service:"EXTENSÃO",client:"D",status:"FINALIZANDO"},{service:"EXTENSÃO",client:"E",status:"FINALIZADO"},
 {service:"APROXIMAÇÃO",client:"F",category:"Auto gestão",status:"EM CONTATO"},{service:"APROXIMAÇÃO",client:"G",category:"Operadora",status:"EM ANÁLISE"}
];
const r=c.operationalModel(rows,"REAJUSTE");assert.equal(r.flow.find(x=>x.key==="FINALIZANDO").count,2);
const e=c.operationalModel(rows,"EXTENSÃO");assert.equal(e.flow.some(x=>x.label==="Finalizando"),false);assert.equal(e.flow.find(x=>x.key==="CREDENCIADOS").label,"Finalizados");
const a=c.operationalModel(rows,"APROXIMAÇÃO");assert.deepEqual(a.flow.map(x=>x.label),["EM ANÁLISE","EM CONTATO"]);
assert.match(c.renderOperational(rows,"REAJUSTE",null),/Fluxo operacional · Reajuste/);
const categories=c.categoryBreakdowns(rows,"APROXIMAÇÃO");assert.deepEqual(categories.map(x=>x.category),["Auto gestão","Operadora"]);assert.equal(categories[0].entries[0].client,"EM CONTATO × F");
assert.match(c.renderOperational(rows,"APROXIMAÇÃO",null),/Categoria · Auto gestão/);console.log("Regras específicas dos gráficos de serviço aprovadas.");
