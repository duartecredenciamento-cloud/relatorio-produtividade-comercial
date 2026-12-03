(() => {
  const norm = value => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim();
  const INACTIVE = ["NAO SE APLICA", "CLIENTE SEM INTERESSE", "AGUARDANDO EDITAL", "AGUARDANDO EDITAIS", "DESCREDENCIADO", "DESCREDENCIADA"];
  const COMPLETED = ["CONCLUIDO", "REALIZADO", "FINALIZADO", "IMPLANTADO", "JA CREDENCIADO"];
  const inactive = row => { const s = norm(row.status); return !!s && INACTIVE.some(x => s === x || s.startsWith(x + " ")); };
  const active = row => !!norm(row.status) && !inactive(row);
  const completed = row => COMPLETED.some(x => norm(row.status) === x || norm(row.status).startsWith(x + " "));
  const overdue = row => ["META PENDENTE — LARANJA", "META PENDENTE — VERMELHA", "META PENDENTE — DATA NÃO INFORMADA"].includes(row.pendingClass);
  const pct = (count, total) => total > 0 ? Math.round(count / total * 1000) / 10 : 0;
  function matchesTimeline(row,t){
    if(!t)return true;const d=String(row.lastContact||"");
    if(t.start||t.end)return Boolean(d)&&(!t.start||d>=t.start)&&(!t.end||d<=t.end);
    if(!t.values?.length)return true;if(!d)return false;
    const [year,month]=d.split("-");
    if(t.mode==="month")return t.values.includes(`${year}-${month}`);
    if(t.mode==="quarter")return t.values.includes(`${year}-Q${Math.ceil(Number(month)/3)}`);
    if(t.mode==="year")return t.values.includes(year);
    return t.values.includes(d);
  }
  function filterProcesses(rows,{multi={},timeline=null,operator="",search=""}={}){
    const q=String(search||"").trim().toLocaleLowerCase("pt-BR"),op=String(operator||"").trim().toLocaleLowerCase("pt-BR");
    return (rows||[]).filter(row=>{
      const hay=[row.client,row.operator,row.service,row.category,row.priority,row.status,row.owner,row.supervisor,row.code,row.source].join(" ").toLocaleLowerCase("pt-BR");
      const matches=(field,value)=>!(multi[field]||[]).length||multi[field].includes(value);
      return (!q||hay.includes(q))&&matches("owner",row.owner||"Responsável não identificado")&&matches("status",row.status||"Sem status")&&matches("supervisor",row.supervisor||"Sem supervisão")&&matches("priority",row.priority||"Sem prioridade")&&matches("category",row.category||"Sem categoria")&&matches("service",row.service||"")&&matches("client",row.client||"Cliente não informado")&&(!op||String(row.operator||"").toLocaleLowerCase("pt-BR").includes(op))&&matchesTimeline(row,timeline);
    });
  }
  function processSummary(rows) {
    const all = rows || [], a = all.filter(active), c = a.filter(completed), progress = a.filter(x => !completed(x));
    const pending = all.filter(x => active(x) && !completed(x) && overdue(x));
    return { total: all.length, active: a.length, inactive: all.filter(inactive).length,
      completed: c.length, inProgress: progress.length, overdue: pending.length,
      activeRate: pct(a.length, a.length), completedRate: pct(c.length, a.length),
      inProgressRate: pct(progress.length, a.length), inactiveRate: pct(all.filter(inactive).length, all.length),
      pendingRate: pct(pending.length, progress.length), pendingDenominator: progress.length };
  }
  function ownerSummary(rows) {
    const groups = new Map();
    for (const row of rows || []) {
      const name = row.owner || "Responsável não identificado";
      if (!groups.has(name)) groups.set(name, { name, processes: 0, completed: 0, inProgress: 0, pending: 0, clients: new Set() });
      const item = groups.get(name); item.processes++;
      if (active(row)) { if (completed(row)) item.completed++; else item.inProgress++; }
      if (active(row) && !completed(row) && overdue(row)) item.pending++;
      if (row.client) item.clients.add(row.client);
    }
    return [...groups.values()].map(item => ({ ...item, clients: item.clients.size,
      completionRate: pct(item.completed, item.completed + item.inProgress),
      pendingRate: pct(item.pending, item.inProgress) }))
      .sort((a,b) => (a.name === "Responsável não identificado") - (b.name === "Responsável não identificado") || a.name.localeCompare(b.name, "pt-BR"));
  }
  function filterQualityRows(qualityRows, filteredProcesses) {
    const key = row => JSON.stringify([
      row.client, row.operator, row.service, row.status, row.lastContact, row.source,
    ].map(value => String(value || "").trim().toLocaleLowerCase("pt-BR")));
    const processKeys = new Set((filteredProcesses || []).map(key));
    return (qualityRows || []).filter(row => {
      // Alertas de arquivo sem cliente são gerais; os alertas de processo seguem o recorte.
      if (!String(row.client || "").trim()) return true;
      return processKeys.has(key(row));
    });
  }
  function goalBreakdown(rows, field) {
    const groups = new Map();
    const missing = field === "owner" ? "Responsável não identificado" : "Cliente não informado";
    for (const row of rows || []) {
      if (!active(row)) continue;
      const name = String(row[field] || missing).trim() || missing;
      if (!groups.has(name)) groups.set(name, { name, total: 0, completed: 0, pending: 0 });
      const item = groups.get(name);
      item.total++;
      if (completed(row)) item.completed++;
      else if (overdue(row)) item.pending++;
    }
    return [...groups.values()].map(item => ({
      ...item,
      completedRate: pct(item.completed, item.total),
      pendingRate: pct(item.pending, item.total),
    })).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, "pt-BR"));
  }
  function sortGoalBreakdown(groups, column, direction="desc") {
    const metricColumn={total:"total",completed:"completedRate",pending:"pendingRate"};
    const key=column==="owner"||column==="client"?"name":(metricColumn[column]||column);
    const factor=direction==="asc"?1:-1;
    return [...(groups||[])].sort((a,b)=>{
      const av=a[key],bv=b[key];
      const result=typeof av==="number"&&typeof bv==="number"?av-bv:String(av||"").localeCompare(String(bv||""),"pt-BR",{sensitivity:"base"});
      return result*factor||String(a.name||"").localeCompare(String(b.name||""),"pt-BR");
    });
  }
  const api = { pct, processSummary, ownerSummary, goalBreakdown, sortGoalBreakdown, active, inactive, completed, overdue, filterProcesses, filterQualityRows, matchesTimeline };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.DuarteMetrics = api;
})();
