(() => {
  const norm = value => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim();
  const INACTIVE = ["NAO SE APLICA", "CLIENTE SEM INTERESSE", "AGUARDANDO EDITAL", "AGUARDANDO EDITAIS", "DESCREDENCIADO", "DESCREDENCIADA"];
  const COMPLETED = ["CONCLUIDO", "REALIZADO", "FINALIZADO", "IMPLANTADO", "JA CREDENCIADO"];
  const inactive = row => { const s = norm(row.status); return !!s && INACTIVE.some(x => s === x || s.startsWith(x + " ")); };
  const active = row => !!norm(row.status) && !inactive(row);
  const completed = row => COMPLETED.some(x => norm(row.status) === x || norm(row.status).startsWith(x + " "));
  const overdue = row => ["META PENDENTE — LARANJA", "META PENDENTE — VERMELHA", "META PENDENTE — DATA NÃO INFORMADA"].includes(row.pendingClass);
  const pct = (count, total) => total > 0 ? Math.round(count / total * 1000) / 10 : 0;
  function isoDay(value) {
    const text = String(value || "").trim();
    const match = text.match(/^(\d{4}-\d{2}-\d{2})(?:$|T)/);
    return match && !Number.isNaN(Date.parse(`${match[1]}T00:00:00Z`)) ? match[1] : "";
  }
  function dayAge(lastContact, referenceDate) {
    const contact = isoDay(lastContact);
    const reference = isoDay(referenceDate) || new Date().toISOString().slice(0, 10);
    if (!contact) return null;
    return Math.floor((Date.parse(`${reference}T00:00:00Z`) - Date.parse(`${contact}T00:00:00Z`)) / 86400000);
  }
  const isGoal = row => Boolean(isoDay(row?.lastContact));
  const isGoalCompleted = (row, referenceDate) => {
    const age = dayAge(row?.lastContact, referenceDate);
    return age !== null && age >= 0 && age <= 7;
  };
  const isGoalPending = (row, referenceDate) => {
    const age = dayAge(row?.lastContact, referenceDate);
    return age !== null && age > 7;
  };
  function goalSummary(rows, referenceDate) {
    const goals = (rows || []).filter(isGoal);
    const completedGoals = goals.filter(row => isGoalCompleted(row, referenceDate)).length;
    const pendingGoals = goals.filter(row => isGoalPending(row, referenceDate)).length;
    return { total: goals.length, completed: completedGoals, pending: pendingGoals,
      completedRate: pct(completedGoals, goals.length), pendingRate: pct(pendingGoals, goals.length) };
  }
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
  function goalBreakdown(rows, field, referenceDate) {
    const groups = new Map();
    const missing = field === "owner" ? "Responsável não identificado" : "Cliente não informado";
    for (const row of rows || []) {
      // Metas são datadas: não dependem de status, inatividade ou prioridade.
      if (!isGoal(row)) continue;
      const name = String(row[field] || missing).trim() || missing;
      if (!groups.has(name)) groups.set(name, { name, total: 0, completed: 0, pending: 0 });
      const item = groups.get(name);
      item.total++;
      if (isGoalCompleted(row, referenceDate)) item.completed++;
      if (isGoalPending(row, referenceDate)) item.pending++;
    }
    return [...groups.values()].map(item => ({
      ...item,
      completedRate: pct(item.completed, item.total),
      pendingRate: pct(item.pending, item.total),
    })).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, "pt-BR"));
  }
  const api = { pct, processSummary, ownerSummary, goalBreakdown, goalSummary, isGoal, isGoalCompleted, isGoalPending, dayAge, active, inactive, completed, overdue, filterProcesses, filterQualityRows, matchesTimeline };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.DuarteMetrics = api;
})();
