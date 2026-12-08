(() => {
  const $ = (s, root=document) => root.querySelector(s);
  const safe = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const fmt = v => new Intl.NumberFormat("pt-BR").format(Number(v) || 0);
  let session = null, dashboardData=null;
  window.DuarteAdmin={isAdmin:false};
  const api = async (url, options={}) => {
    const response = await fetch(url, {credentials:"same-origin", cache:"no-store", ...options,
      headers:{"Accept":"application/json", ...(options.body?{"Content-Type":"application/json"}:{}), ...(options.headers||{})}});
    const payload = await response.json().catch(()=>({}));
    if (!response.ok) throw new Error(payload.error || "Não foi possível concluir a operação.");
    return payload;
  };
  const toast = msg => {
    const el=$("#toast"); if(!el)return;
    el.textContent=msg;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),3500);
  };
  function filtersQuery(){
    const params=new URLSearchParams();
    try {
      const saved=JSON.parse(sessionStorage.getItem("duarte-dashboard-filters-v1")||"{}");
      const fields={client:"client",owner:"owner",status:"status",supervisor:"supervisor",priority:"priority",category:"category",service:"service"};
      for(const [key,field] of Object.entries(fields)){
        for(const value of (saved.multi?.[key]||[])) params.append(field,String(value));
      }
      if(saved.search)params.set("search",saved.search);
      if(saved.operator)params.set("operator",saved.operator);
      const t=saved.timeline||{};
      if(t.start)params.set("date_from",t.start);
      if(t.end)params.set("date_to",t.end);
      if(!t.start&&!t.end&&t.values?.length){params.set("timeline_mode",t.mode||"day");for(const value of t.values)params.append("timeline_value",String(value));}
    }catch{}
    const operator=$("#filterOperator")?.value;if(operator)params.set("operator",operator);
    const search=$("#globalSearch")?.value;if(search)params.set("search",search);
    return params.toString();
  }
  function setActiveAdminLinks(isAdmin){
    document.querySelectorAll("[data-admin-only]").forEach(el=>{el.hidden=!isAdmin;});
    if(!isAdmin && ["dashboard-geral","painel-admin"].includes(location.hash.slice(1))) {
      history.replaceState({view:"resumo"},"","#resumo");
      document.body.dataset.view="resumo";
      document.querySelectorAll(".view-panel").forEach(el=>el.classList.toggle("active",el.id==="view-resumo"));
      document.querySelectorAll(".nav-item").forEach(el=>el.classList.toggle("active",el.dataset.view==="resumo"));
      const crumb=$("#crumb");if(crumb)crumb.textContent="Resumo executivo";
    }
  }
  async function init(){
    try{session=await api("/api/session");}catch{return;}
    const admin=session.role==="Admin";
    window.DuarteAdmin={isAdmin:admin};
    setActiveAdminLinks(admin);
    const profile=$(".profile small");if(profile)profile.textContent=`${session.role} · sessão privada`;
    const avatar=$(".profile-avatar");if(avatar)avatar.textContent=(session.username||"DU").slice(0,2).toUpperCase();
    if(admin){
      await Promise.allSettled([loadDashboard(),loadAdmin()]);
      document.addEventListener("click",handleClick);
    }
    window.addEventListener("duarte:dashboard-refresh",()=>{
      if(session?.role==="Admin" && location.hash==="#dashboard-geral") loadDashboard();
    });
    window.addEventListener("hashchange",()=>{
      if(!session || session.role!=="Admin")return;
      const view=location.hash.slice(1);
      if(view==="dashboard-geral")loadDashboard();
      if(view==="painel-admin")loadAdmin();
    });
    document.addEventListener("visibilitychange",()=>{if(!document.hidden&&session?.role==="Admin"&&location.hash==="#dashboard-geral")loadDashboard()});
  }
  function downloadCsv(name,headers,rows){if(!rows.length){toast("Não há dados para exportar.");return}const quote=v=>'"'+String(v??"").replaceAll('"','""')+'"';const csv=[headers.map(quote).join(";"),...rows.map(row=>row.map(quote).join(";"))].join("\r\n");const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);toast("Exportação CSV criada.")}
  function attachAdminExports(host){host.querySelectorAll(".admin-card").forEach(card=>{if(!card.querySelector(".admin-table,.admin-bars,.admin-alert-list"))return;const head=card.querySelector(".admin-card-head");if(!head||head.querySelector("[data-admin-action='export-panel']"))return;const button=document.createElement("button");button.type="button";button.className="outline-button";button.dataset.adminAction="export-panel";button.textContent="⇩ Exportar CSV";head.append(button)})}
  function exportAdminPanel(button){const card=button.closest(".admin-card");if(!card)return;const title=card.querySelector("h2")?.textContent||"dados_admin";const slug=title.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"_").replace(/^_|_$/g,"")||"dados_admin";const table=card.querySelector("table");if(table){const headers=[...table.querySelectorAll("thead th")].map(x=>x.textContent.trim());const rows=[...table.querySelectorAll("tbody tr")].map(tr=>[...tr.querySelectorAll("td")].map(td=>td.innerText.trim()));downloadCsv(`${slug}.csv`,headers,rows);return}const bars=[...card.querySelectorAll(".admin-bar-row")];if(bars.length){downloadCsv(`${slug}.csv`,["Serviço","Processos","Resumo"],bars.map(row=>[row.querySelector("b")?.textContent.trim(),row.querySelector("strong")?.textContent.trim(),row.querySelector("small")?.textContent.trim()]));return}const items=[...card.querySelectorAll(".admin-alert-list > div")];downloadCsv(`${slug}.csv`,["Item","Quantidade"],items.map(row=>[row.querySelector("span")?.textContent.trim(),row.querySelector("b")?.textContent.trim()]))}
  async function loadDashboard(){
    const host=$("#view-dashboard-geral");if(!host)return;
    host.innerHTML=`<div class="admin-heading"><div><span class="admin-eyebrow">VISÃO EXECUTIVA · DADOS REAIS</span><h1>Dashboard Geral<span>.</span></h1><p>Indicadores do recorte atual, respeitando os filtros globais aplicados.</p></div><button class="admin-button" data-admin-action="reload-dashboard">Atualizar dados</button></div><div class="admin-loading">Consolidando indicadores do sistema…</div>`;
    try{
      const query=filtersQuery();
      const d=await api("/api/admin/dashboard"+(query?"?"+query:""));
      dashboardData=d;
      const k=d.kpis||{}, services=d.services||[], owners=d.owners||[], procs=d.processes||[];
      const scope=query?"Filtros globais aplicados":"Todos os registros disponíveis";
      const max=Math.max(1,...services.map(x=>Number(x.active)||0));
      const normStatus=v=>String(v||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toUpperCase().trim();
      const inactiveNames=["NAO SE APLICA","CLIENTE SEM INTERESSE","AGUARDANDO EDITAL","AGUARDANDO EDITAIS","DESCREDENCIADO","DESCREDENCIADA"];
      const isInactive=p=>{const s=normStatus(p.status);return !!s&&inactiveNames.some(x=>s===x||s.startsWith(x+" "));};
      const isActive=p=>!!normStatus(p.status)&&!isInactive(p);
      const isDone=p=>["CONCLUIDO","REALIZADO","FINALIZADO","IMPLANTADO","JA CREDENCIADO"].some(x=>normStatus(p.status)===x||normStatus(p.status).startsWith(x+" "));
      const contactStamp=p=>{const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(String(p.lastContact||"").trim());if(!m)return null;const stamp=Date.UTC(+m[1],+m[2]-1,+m[3]),d=new Date(stamp);return d.getUTCFullYear()===+m[1]&&d.getUTCMonth()===+m[2]-1&&d.getUTCDate()===+m[3]?stamp:null;};
      const todayStamp=()=>{const d=new Date();return Date.UTC(d.getFullYear(),d.getMonth(),d.getDate());};
      const goalRealized=p=>{const stamp=contactStamp(p);return stamp!==null&&(todayStamp()-stamp)/86400000<=7;};
      const goalIsPending=p=>{const stamp=contactStamp(p);return stamp!==null&&(todayStamp()-stamp)/86400000>7;};
      const activeRows=procs.filter(isActive), processDone=activeRows.filter(isDone);
      const goalRows=procs.filter(p=>contactStamp(p)!==null), goalDone=goalRows.filter(goalRealized), goalPending=goalRows.filter(goalIsPending);
      const goalTotal=goalRows.length;
      const inactiveTotal=procs.filter(isInactive).length;
      const goalPendingRate=goalTotal?Math.round(goalPending.length/goalTotal*100):0;
      const clients=Object.values(procs.reduce((acc,p)=>{const key=p.client||"Cliente não informado";(acc[key]??={name:key,processes:0,owners:new Set()}).processes++;if(p.owner)acc[key].owners.add(p.owner);return acc;},{})).sort((a,b)=>b.processes-a.processes).slice(0,12);
      const statuses=Object.entries(procs.reduce((acc,p)=>{const key=p.status||"Sem status";acc[key]=(acc[key]||0)+1;return acc;},{})).sort((a,b)=>b[1]-a[1]).slice(0,10);
      host.innerHTML=`
        <div class="admin-heading"><div><span class="admin-eyebrow">VISÃO EXECUTIVA · ${safe(scope.toUpperCase())}</span><h1>Dashboard Geral<span>.</span></h1><p>Atualizado em ${safe(d.updatedAt||"aguardando primeira leitura")} · ${fmt(procs.length)} registros no recorte</p></div><div class="admin-heading-actions"><button class="outline-button" data-admin-action="export-dashboard">⇩ Exportar CSV</button><button class="admin-button" data-admin-action="reload-dashboard">↻ Atualizar dados</button></div></div>
        <section class="admin-kpis">
          <article class="admin-kpi"><small>PROCESSOS ATIVOS</small><strong>${fmt(activeRows.length)}</strong><span>${fmt(Math.max(0,activeRows.length-processDone.length))} em andamento</span></article>
          <article class="admin-kpi"><small>CONCLUÍDOS</small><strong>${fmt(processDone.length)}</strong><span>${fmt(activeRows.length?processDone.length/activeRows.length*100:0)}% dos processos ativos</span></article>
          <article class="admin-kpi"><small>PENDÊNCIAS</small><strong>${fmt(goalPending.length)}</strong><span>${fmt(inactiveTotal)} processos inativos</span></article>
          <article class="admin-kpi"><small>RESPONSÁVEIS</small><strong>${fmt(k.owners)}</strong><span>${fmt(k.unassigned)} sem identificação</span></article>
          <article class="admin-kpi"><small>CLIENTES</small><strong>${fmt(new Set(procs.map(p=>p.client).filter(Boolean)).size)}</strong><span>Clientes no recorte</span></article>
          <article class="admin-kpi"><small>TAXA DE CONCLUSÃO</small><strong>${fmt(k.completionRate)}%</strong><span>Concluídos / ativos</span></article>
          <article class="admin-kpi"><small>TOTAL DE METAS CONSIDERADO</small><strong>${fmt(goalTotal)}</strong><span>Processos com data válida de último contato</span></article>
          <article class="admin-kpi"><small>METAS REALIZADAS</small><strong>${fmt(goalDone.length)}</strong><span>${fmt(goalTotal?goalDone.length/goalTotal*100:0)}% do total de metas datadas</span></article>
          <article class="admin-kpi"><small>METAS PENDENTES</small><strong>${fmt(goalPending.length)}</strong><span>${fmt(goalPendingRate)}% do total de metas datadas · contato acima de 7 dias</span></article>
        </section>
        <section class="admin-dashboard-grid">
          <article class="admin-card"><div class="admin-card-head"><div><h2>Distribuição por serviço</h2><p>Processos ativos por módulo</p></div></div>
            <div class="admin-bars">${services.map(s=>`<div class="admin-bar-row"><div><b>${safe(s.name)}</b><strong>${fmt(s.active)}</strong></div><div class="admin-bar-track"><i style="width:${Math.max(0,Math.min(100,(Number(s.active)||0)/max*100))}%"></i></div><small>${fmt(s.completed)} concluídos · ${fmt(s.pending)} pendentes</small></div>`).join("")||'<p class="admin-empty">Sem dados disponíveis.</p>'}</div>
          </article>
          <article class="admin-card"><div class="admin-card-head"><div><h2>Qualidade e atenção</h2><p>Itens que exigem revisão</p></div></div>
            <div class="admin-alert-list">
              <div><span>Responsáveis não identificados</span><b>${fmt(k.unassigned)}</b></div>
              <div><span>Registros para revisão</span><b>${fmt(k.markerReview)}</b></div>
              ${(d.qualitySummary||[]).slice(0,8).map(q=>`<div><span>${safe(q.type)}</span><b>${fmt(q.count)}</b></div>`).join("")||'<p class="admin-empty">Nenhum alerta de qualidade no recorte.</p>'}
            </div>
          </article>
          <article class="admin-card"><div class="admin-card-head"><div><h2>Prioridades do credenciamento</h2><p>Distribuição por prioridade no recorte</p></div></div>
            <div class="admin-alert-list">${(d.priorities||[]).map(item=>`<div><span>${safe(item.name)}</span><b>${fmt(item.processes)}</b></div>`).join("")||'<p class="admin-empty">Sem prioridades de credenciamento disponíveis.</p>'}</div>
          </article>
        </section>
        <section class="admin-dashboard-grid">
          <article class="admin-card"><div class="admin-card-head"><div><h2>Clientes com maior volume</h2><p>Quantidade de processos no recorte</p></div></div>
            <div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>CLIENTE</th><th>PROCESSOS</th><th>RESPONSÁVEIS</th></tr></thead><tbody>${clients.map(c=>`<tr><td>${safe(c.name)}</td><td>${fmt(c.processes)}</td><td>${fmt(c.owners.size)}</td></tr>`).join("")||'<tr><td colspan="3" class="admin-empty">Sem clientes no recorte.</td></tr>'}</tbody></table></div>
          </article>
          <article class="admin-card"><div class="admin-card-head"><div><h2>Distribuição por status</h2><p>Processos por situação atual</p></div></div>
            <div class="admin-alert-list">${statuses.map(([name,count])=>`<div><span>${safe(name)}</span><b>${fmt(count)}</b></div>`).join("")||'<p class="admin-empty">Sem status disponíveis.</p>'}</div>
          </article>
        </section>
        <article class="admin-card admin-table-card"><div class="admin-card-head"><div><h2>Resultado por responsável</h2><p>Carteira, conclusão e pendências</p></div></div>
          <div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>RESPONSÁVEL</th><th>CLIENTES</th><th>PROCESSOS</th><th>CONCLUÍDOS</th><th>PENDÊNCIAS</th><th>CONCLUSÃO</th></tr></thead><tbody>
          ${owners.map(o=>`<tr><td>${safe(o.name)}</td><td>${fmt(o.clients)}</td><td>${fmt(o.processes)}</td><td>${fmt(o.completed)}</td><td>${fmt(o.pending)}</td><td><span class="admin-rate">${fmt(o.completionRate)}%</span></td></tr>`).join("")||'<tr><td colspan="6" class="admin-empty">Nenhum responsável disponível.</td></tr>'}
          </tbody></table></div></article>
        <p class="admin-footnote">A evolução temporal não é exibida porque o pacote recebido não contém histórico consolidado confiável. Os indicadores refletem exclusivamente os registros disponíveis no recorte.</p>`;
      attachAdminExports(host);
    }catch(err){host.innerHTML=`<div class="admin-heading"><div><span class="admin-eyebrow">VISÃO EXECUTIVA</span><h1>Dashboard Geral<span>.</span></h1></div></div><div class="admin-error">${safe(err.message)}</div>`;}
  }
  async function loadAdmin(){
    const host=$("#view-painel-admin");if(!host)return;
    host.innerHTML=`<div class="admin-heading"><div><span class="admin-eyebrow">CONTROLE E GOVERNANÇA</span><h1>Painel Admin<span>.</span></h1><p>Usuários, permissões, auditoria e cadastro oficial.</p></div></div><div class="admin-loading">Carregando controles administrativos…</div>`;
    try{
      const d=await api("/api/admin/users");
      host.innerHTML=`
        <div class="admin-heading"><div><span class="admin-eyebrow">CONTROLE E GOVERNANÇA</span><h1>Painel Admin<span>.</span></h1><p>Gerencie contas e acompanhe as ações administrativas.</p></div></div>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Criar acessos dos responsáveis</h2><p>Cria contas para os responsáveis distintos da planilha ativa. O usuário é derivado do nome; a senha temporária não é armazenada em texto e deverá ser trocada no primeiro acesso.</p></div></div>
          <form class="admin-create-form" id="adminProvisionOperators"><label>Senha temporária<input name="initialPassword" type="password" minlength="12" maxlength="1024" autocomplete="new-password" required placeholder="Defina a senha inicial compartilhada"></label><label>Confirmar senha temporária<input name="confirmPassword" type="password" minlength="12" maxlength="1024" autocomplete="new-password" required placeholder="Digite a mesma senha"></label><button class="admin-button" type="submit">Criar contas da planilha</button></form><div id="adminProvisionResult" class="admin-inline-result" aria-live="polite">As contas existentes não serão alteradas.</div>
        </section>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Criar usuário</h2><p>Novas contas começam como Visualizador. O token de definição de senha é exibido uma única vez.</p></div></div>
          <form class="admin-create-form" id="adminCreateUser"><label>Nome de usuário<input name="username" minlength="3" maxlength="32" required pattern="[A-Za-z0-9][A-Za-z0-9._-]{2,31}" placeholder="ex.: usuario.duarte"></label><button class="admin-button" type="submit">Criar usuário</button></form><div id="adminCreateResult" aria-live="polite"></div>
        </section>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Usuários e permissões</h2><p>O administrador inicial é gerenciado pelas variáveis privadas do Railway.</p></div><span class="admin-count">${d.users.length} contas</span></div>
          <div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>USUÁRIO</th><th>RESPONSÁVEL</th><th>PERFIL</th><th>ESTADO</th><th>ORIGEM</th><th>AÇÕES</th></tr></thead><tbody>
          ${d.users.map(u=>`<tr><td><b>${safe(u.username)}</b></td><td>${safe(u.operatorName||"—")}</td><td>${safe(u.role)}</td><td><span class="admin-state ${u.status==="Ativa"?"active":"blocked"}">${safe(u.status)}${u.mustChangePassword?" · trocar senha":""}</span></td><td>${safe(u.source)}</td><td>${u.source==="Railway"?'<small>Configuração externa</small>':`<div class="admin-actions"><button data-admin-action="role" data-user="${safe(u.username)}" data-role="${u.role==="Admin"?"Visualizador":"Admin"}">${u.role==="Admin"?"Tornar Visualizador":"Tornar Admin"}</button><button data-admin-action="${u.status==="Ativa"?"block":"unblock"}" data-user="${safe(u.username)}">${u.status==="Ativa"?"Bloquear":"Desbloquear"}</button><button data-admin-action="reset" data-user="${safe(u.username)}">Reset de senha</button></div>`}</td></tr>`).join("")}
          </tbody></table></div></section>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Cadastro de clientes e responsáveis</h2><p>Substitua a planilha oficial pelo arquivo atualizado. O servidor valida antes de trocar a versão ativa.</p></div></div>
          <form id="adminRosterForm" class="admin-upload-form"><label>Planilha oficial (.xlsx)<input type="file" id="adminRosterFile" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required></label><button class="admin-button" type="submit">Validar e substituir</button></form><div id="adminRosterResult" class="admin-inline-result" aria-live="polite">Cadastro carregado no caminho configurado pelo sistema.</div>
        </section>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Histórico de acessos</h2><p>Últimos registros de login; sem senhas ou tokens.</p></div></div>
          <div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>DATA/HORA</th><th>USUÁRIO</th><th>RESULTADO</th><th>MOTIVO</th></tr></thead><tbody>${(d.loginLogs||[]).map(l=>`<tr><td>${safe(l.timestamp)}</td><td>${safe(l.username)}</td><td>${safe(l.result)}</td><td>${safe(l.reason||"—")}</td></tr>`).join("")||'<tr><td colspan="4" class="admin-empty">Nenhum login registrado nesta instância.</td></tr>'}</tbody></table></div>
        </section>
        <section class="admin-card"><div class="admin-card-head"><div><h2>Auditoria administrativa</h2><p>Alterações de perfil, bloqueios, resets e substituição da planilha.</p></div></div>
          <div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>DATA/HORA</th><th>AÇÃO</th><th>RESPONSÁVEL</th><th>ALVO</th><th>DETALHE</th></tr></thead><tbody>${(d.adminLogs||[]).map(l=>`<tr><td>${safe(l.timestamp)}</td><td>${safe(l.action)}</td><td>${safe(l.actor)}</td><td>${safe(l.target)}</td><td>${safe(l.detail)}</td></tr>`).join("")||'<tr><td colspan="5" class="admin-empty">Nenhuma ação administrativa registrada.</td></tr>'}</tbody></table></div>
        </section>`;
      attachAdminExports(host);
      $("#adminCreateUser")?.addEventListener("submit",createUser);
      $("#adminProvisionOperators")?.addEventListener("submit",provisionOperators);
      $("#adminRosterForm")?.addEventListener("submit",uploadRoster);
    }catch(err){host.innerHTML=`<div class="admin-heading"><div><span class="admin-eyebrow">CONTROLE E GOVERNANÇA</span><h1>Painel Admin<span>.</span></h1></div></div><div class="admin-error">${safe(err.message)}</div>`;}
  }
  async function createUser(e){
    e.preventDefault();const username=new FormData(e.currentTarget).get("username");
    try{
      const r=await api("/api/admin/users",{method:"POST",body:JSON.stringify({username})});
      $("#adminCreateResult").innerHTML=`<div class="admin-token-box"><b>Usuário ${safe(r.username)} criado.</b><p>Envie este token ao usuário. Ele deverá acessar <code>/reset-senha.html</code> e definir uma senha com no mínimo 12 caracteres. O token expira em 30 minutos e não será exibido novamente.</p><code>${safe(r.resetToken)}</code><button type="button" data-admin-action="copy-token" data-token="${safe(r.resetToken)}">Copiar token</button></div>`;
      e.currentTarget.reset();await loadAdmin();
      // Keep the one-time token visible after refreshing the table.
      const result=$("#adminCreateResult"); if(result)result.innerHTML=`<div class="admin-token-box"><b>Usuário ${safe(r.username)} criado.</b><p>Token único · validade de 30 minutos · acesse /reset-senha.html</p><code>${safe(r.resetToken)}</code><button type="button" data-admin-action="copy-token" data-token="${safe(r.resetToken)}">Copiar token</button></div>`;
    }catch(err){toast(err.message);}
  }
  async function provisionOperators(e){
    e.preventDefault();
    const form=e.currentTarget;
    const initialPassword=form.elements.initialPassword.value;
    const confirmPassword=form.elements.confirmPassword.value;
    if(initialPassword!==confirmPassword){toast("A confirmação da senha temporária não confere.");return;}
    const out=$("#adminProvisionResult");
    out.textContent="Criando as contas que ainda não existem…";
    try{
      const result=await api("/api/admin/provision-operators",{method:"POST",body:JSON.stringify({initialPassword,confirmPassword})});
      form.reset();
      const lines=[];
      if(result.created?.length)lines.push(`<b>Contas criadas — compartilhe estes usuários e a senha temporária por canal seguro:</b><ul>${result.created.map(item=>`<li>${safe(item.operatorName)} — <code>${safe(item.username)}</code></li>`).join("")}</ul>`);
      if(result.existing?.length)lines.push(`<b>Já tinham conta; credenciais mantidas:</b><ul>${result.existing.map(item=>`<li>${safe(item.operatorName)} — <code>${safe(item.username)}</code></li>`).join("")}</ul>`);
      if(result.conflicts?.length)lines.push(`<b>Precisam de revisão:</b><ul>${result.conflicts.map(item=>`<li>${safe(item.operatorName)}${item.username?` (${safe(item.username)})`:""} — ${safe(item.reason)}</li>`).join("")}</ul>`);
      const message=lines.join("")||"Nenhuma conta nova foi necessária.";
      await loadAdmin();
      const refreshed=$("#adminProvisionResult");if(refreshed){refreshed.innerHTML=message;refreshed.classList.toggle("error",!!result.conflicts?.length);}
      toast(`${fmt(result.created?.length)} conta(s) criada(s); senha temporária obrigatória no primeiro acesso.`);
    }catch(err){out.textContent=err.message;out.classList.add("error");}
  }
  async function uploadRoster(e){
    e.preventDefault();const file=$("#adminRosterFile")?.files?.[0];if(!file)return;
    const out=$("#adminRosterResult");if(file.size>5*1024*1024||!file.name.toLowerCase().endsWith(".xlsx")){out.textContent="Selecione um arquivo .xlsx de até 5 MB.";return;}
    out.textContent="Validando estrutura e conteúdo no servidor…";
    try{
      const bytes=new Uint8Array(await file.arrayBuffer());let binary="";for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));
      const r=await api("/api/responsibles",{method:"POST",body:JSON.stringify({filename:file.name,content_base64:btoa(binary)})});
      out.textContent=`Cadastro substituído com sucesso: ${fmt(r.rows)} linhas válidas. Atualize as matrizes para recalcular as associações.`;
      toast("Cadastro oficial atualizado.");await loadAdmin();
    }catch(err){out.textContent=err.message;out.classList.add("error");}
  }
  async function handleClick(e){
    const btn=e.target.closest("[data-admin-action]");if(!btn)return;
    const action=btn.dataset.adminAction,user=btn.dataset.user;
    try{
      if(action==="export-dashboard"){const rows=dashboardData?.processes||[];const cols=[["Código","code"],["Cliente","client"],["Operadora","operator"],["Serviço","service"],["Categoria","category"],["Prioridade","priority"],["Status","status"],["Responsável","owner"],["Último contato","lastContact"]];downloadCsv("dashboard_geral.csv",cols.map(x=>x[0]),rows.map(row=>cols.map(x=>row[x[1]])));return;}
      if(action==="export-panel"){exportAdminPanel(btn);return;}
      if(action==="reload-dashboard"){await loadDashboard();return;}
      if(action==="copy-token"){await navigator.clipboard.writeText(btn.dataset.token||"");toast("Token copiado.");return;}
      if(action==="role"){
        await api("/api/admin/user-action",{method:"POST",body:JSON.stringify({username:user,action:"role",role:btn.dataset.role})});
        toast("Perfil atualizado.");
      }else if(action==="block"||action==="unblock"){
        await api("/api/admin/user-action",{method:"POST",body:JSON.stringify({username:user,action})});
        toast(action==="block"?"Conta bloqueada.":"Conta desbloqueada.");
      }else if(action==="reset"){
        const r=await api("/api/admin/reset-password",{method:"POST",body:JSON.stringify({username:user})});
        await loadAdmin();
        const host=$("#view-painel-admin");const note=document.createElement("div");note.className="admin-token-box";
        note.innerHTML=`<b>Reset iniciado para ${safe(r.username)}.</b><p>Envie o token ao usuário. Ele deverá acessar /reset-senha.html. Validade: 30 minutos.</p><code>${safe(r.resetToken)}</code><button type="button" data-admin-action="copy-token" data-token="${safe(r.resetToken)}">Copiar token</button>`;
        host.prepend(note);
        return;
      }
      await loadAdmin();
    }catch(err){toast(err.message);}
  }
  init();
})();