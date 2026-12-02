(() => {
  const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const normalize = value => String(value ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim();
  const inactive = status => ["NAO SE APLICA", "CLIENTE SEM INTERESSE", "AGUARDANDO EDITAL", "AGUARDANDO EDITAIS", "DESCREDENCIADO", "DESCREDENCIADA"].some(term => normalize(status) === term || normalize(status).startsWith(term + " "));
  const completed = status => ["CONCLUIDO", "REALIZADO", "FINALIZADO", "IMPLANTADO", "JA CREDENCIADO"].some(term => normalize(status) === term || normalize(status).startsWith(term + " "));
  const finalizing = status => /AGUARDANDO CONTRATO|IMPLANTACAO/.test(normalize(status));
  const isFlow = (process, flow) => {
    const status = process.status || "";
    if (inactive(status)) return flow === "INATIVOS";
    if (completed(status)) return flow === "CREDENCIADOS";
    if (!normalize(status)) return false;
    return finalizing(status) ? flow === "FINALIZANDO" : flow === "NAO FINALIZANDO";
  };
  const COLORS = { "FINALIZANDO": ["#28c998", "#63e6bd"], "NAO FINALIZANDO": ["#f3a53a", "#ffd477"], "INATIVOS": ["#ee526c", "#ff8794"], "CREDENCIADOS": ["#4a8cff", "#62c8ff"] };
  const FLOW_LABELS = [["FINALIZANDO", "Finalizando"], ["NAO FINALIZANDO", "Não finalizando"], ["CREDENCIADOS", "Credenciados"], ["INATIVOS", "Inativos"]];
  const fmt = n => new Intl.NumberFormat("pt-BR").format(Number(n) || 0);

  function groupByClient(rows, predicate) {
    const grouped = new Map();
    rows.filter(row => row.service === "CREDENCIAMENTO" && predicate(row)).forEach(row => {
      const client = String(row.client || "Cliente não informado").trim() || "Cliente não informado";
      grouped.set(client, (grouped.get(client) || 0) + 1);
    });
    return [...grouped.entries()].map(([client, count]) => ({ client, count })).sort((a, b) => b.count - a.count || a.client.localeCompare(b.client, "pt-BR"));
  }

  function model(processes) {
    const rows = Array.isArray(processes) ? processes : [];
    const cred = rows.filter(row => row.service === "CREDENCIAMENTO");
    const flow = FLOW_LABELS.map(([key, label]) => ({ key, label, count: cred.filter(row => isFlow(row, key)).length, color: COLORS[key][0], colorLight: COLORS[key][1] }));
    const awaiting = groupByClient(cred, row => !inactive(row.status) && !completed(row.status) && /AGUARDANDO CONTRATO/.test(normalize(row.status)));
    const negotiation = groupByClient(cred, row => !inactive(row.status) && !completed(row.status) && /EM NEGOCIACAO/.test(normalize(row.status)));
    return { total: cred.length, flow, awaiting, negotiation };
  }

  function barCard(title, subtitle, entries, activeFilter) {
    const width = 820, top = 42, rowHeight = 31, chartHeight = Math.max(116, top + entries.length * rowHeight + 22);
    const left = 250, right = 737, barWidth = right - left, max = Math.max(1, ...entries.map(item => item.count));
    const id = `bar-${String(title).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-")}`;
    const grid = [0, .25, .5, .75, 1].map(fraction => {
      const x = left + barWidth * fraction, tick = max * fraction;
      return `<line x1="${x}" y1="27" x2="${x}" y2="${chartHeight - 9}" class="chart-grid-line"/><text x="${x}" y="20" text-anchor="middle" class="chart-axis-label">${Number.isInteger(tick) ? fmt(tick) : Number(tick.toFixed(1))}</text>`;
    }).join("");
    const total = entries.reduce((sum, item) => sum + item.count, 0);
    const bars = entries.map((item, index) => {
      const y = top + index * rowHeight, w = item.count ? Math.max(3, item.count / max * barWidth) : 0;
      const selected = activeFilter?.type === "client" && activeFilter.value === item.client;
      const limit = typeof window !== "undefined" && window.innerWidth <= 460 ? 20 : 34;
      const label = item.client.length > limit ? `${item.client.slice(0, limit - 1)}…` : item.client;
      const percent = total ? Math.round(item.count / total * 100) : 0;
      return `<g class="client-chart-row${selected ? " is-selected" : ""}" role="button" tabindex="0" data-visual-filter="client" data-filter-value="${escapeHtml(item.client)}" data-filter-label="Cliente: ${escapeHtml(item.client)}" aria-pressed="${selected}"><title>${escapeHtml(item.client)}: ${fmt(item.count)} processo(s), ${percent}%. Clique para filtrar.</title><rect x="5" y="${y - 14}" width="808" height="28" rx="9" class="chart-row-hit"/><text x="14" y="${y + 4}" class="chart-client-label">${escapeHtml(label)}</text><rect x="${left}" y="${y - 6}" width="${barWidth}" height="12" rx="6" class="chart-bar-track"/><rect x="${left}" y="${y - 6}" width="${w}" height="12" rx="6" class="chart-bar" style="fill:url(#${selected ? `${id}-selected` : id})"/><text x="${Math.min(right + 12, left + w + 12)}" y="${y + 4}" class="chart-value-label">${fmt(item.count)}</text></g>`;
    }).join("");
    const empty = entries.length ? "" : `<div class="chart-empty"><span>◇</span><b>Nenhum processo neste recorte</b><small>Os gráficos acompanham os filtros ativos.</small></div>`;
    return `<article class="panel chart-card client-chart-card"><div class="panel-heading"><div><span class="chart-kicker">ANÁLISE POR CLIENTE</span><h3>${escapeHtml(title)}</h3><p>${escapeHtml(subtitle)}</p></div><span class="chart-count"><i></i>${fmt(entries.length)} clientes</span></div>${empty}<div class="bar-chart-scroll"${entries.length ? "" : " hidden"}><svg class="client-bar-chart" viewBox="0 0 ${width} ${chartHeight}" role="img" aria-label="${escapeHtml(title)}"><defs><linearGradient id="${id}" x1="0" x2="1"><stop offset="0" stop-color="#358cf4"/><stop offset="1" stop-color="#53d6e8"/></linearGradient><linearGradient id="${id}-selected" x1="0" x2="1"><stop offset="0" stop-color="#ff9418"/><stop offset="1" stop-color="#ffd06f"/></linearGradient></defs>${grid}${bars}</svg></div><p class="chart-hint"><span>↗</span> Selecione uma barra para filtrar por cliente</p></article>`;
  }

  function flowCard(chart, activeFilter) {
    const total = chart.flow.reduce((sum, item) => sum + item.count, 0), radius = 76, circumference = 2 * Math.PI * radius;
    let offset = 0;
    const slices = chart.flow.filter(item => item.count > 0).map((item, index) => {
      const fraction = item.count / total, length = Math.max(0, fraction * circumference - 3), percent = Math.round(fraction * 100);
      const selected = activeFilter?.type === "flow" && activeFilter.value === item.key;
      const html = `<g class="donut-segment${selected ? " is-selected" : ""}" role="button" tabindex="0" data-visual-filter="flow" data-filter-value="${item.key}" data-filter-label="Fluxo: ${item.label}" aria-pressed="${selected}"><title>${item.label}: ${fmt(item.count)} processo(s), ${percent}%. Clique para filtrar.</title><circle cx="130" cy="115" r="${radius}" fill="none" stroke="url(#flow-gradient-${index})" stroke-width="25" stroke-dasharray="${length} ${circumference}" stroke-dashoffset="${-offset}" transform="rotate(-90 130 115)" class="donut-arc"/></g>`;
      offset += fraction * circumference;
      return html;
    }).join("");
    const gradients = chart.flow.map((item, index) => `<linearGradient id="flow-gradient-${index}" x1="0" y1="0" x2="1" y2="1"><stop stop-color="${item.color}"/><stop offset="1" stop-color="${item.colorLight}"/></linearGradient>`).join("");
    const legend = chart.flow.map(item => {
      const percent = total ? Math.round(item.count / total * 100) : 0, selected = activeFilter?.type === "flow" && activeFilter.value === item.key;
      return `<button type="button" class="flow-legend-item${selected ? " is-selected" : ""}" data-visual-filter="flow" data-filter-value="${item.key}" data-filter-label="Fluxo: ${item.label}" aria-pressed="${selected}"><i style="--flow-color:${item.color};--flow-glow:${item.color}66"></i><span>${item.label}</span><b>${fmt(item.count)}</b><small>${percent}%</small></button>`;
    }).join("");
    const empty = total ? "" : `<div class="chart-empty"><span>◇</span><b>Sem processos de credenciamento</b><small>Amplie ou limpe os filtros para ver a distribuição.</small></div>`;
    return `<article class="panel chart-card flow-chart-card"><div class="panel-heading"><div><span class="chart-kicker">VISÃO DO PIPELINE</span><h3>Fluxo operacional · Credenciamento</h3><p>Distribuição dos status no recorte atual</p></div><span class="chart-count"><i></i>${fmt(total)} processos</span></div>${empty}<div class="flow-chart-layout"${total ? "" : " hidden"}><div class="donut-wrap"><svg class="flow-pie-chart" viewBox="0 0 260 230" role="img" aria-label="Gráfico de fluxo operacional do credenciamento"><defs>${gradients}</defs><circle cx="130" cy="115" r="76" class="donut-track"/>${slices}<circle cx="130" cy="115" r="58" class="donut-hole"/><text x="130" y="111" class="pie-total">${fmt(total)}</text><text x="130" y="132" class="pie-total-caption">PROCESSOS</text></svg><div class="donut-caption"><span class="donut-live-dot"></span>Recorte atual</div></div><div class="flow-legend">${legend}</div></div><p class="chart-hint"><span>↗</span> Selecione uma fatia ou legenda para filtrar</p></article>`;
  }

  function renderCredenciamento(processes, activeFilter) {
    const chart = model(processes);
    return `<section class="credential-chart-grid" aria-label="Gráficos de credenciamento">${flowCard(chart, activeFilter)}${barCard("Aguardando contrato × cliente", "Processos aguardando contrato por cliente", chart.awaiting, activeFilter)}${barCard("Em negociação × cliente", "Processos em negociação por cliente", chart.negotiation, activeFilter)}</section>`;
  }

  const api = { model, renderCredenciamento };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.DuarteCharts = api;
})();
