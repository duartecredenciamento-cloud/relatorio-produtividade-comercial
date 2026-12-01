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
  const COLORS = { "FINALIZANDO": "#39d59c", "NAO FINALIZANDO": "#ffbd35", "INATIVOS": "#ff536d", "CREDENCIADOS": "#16b87a" };
  const FLOW_LABELS = [
    ["FINALIZANDO", "Finalizando"],
    ["NAO FINALIZANDO", "Não finalizando"],
    ["CREDENCIADOS", "Credenciados"],
    ["INATIVOS", "Inativos"]
  ];

  function groupByClient(rows, predicate) {
    const grouped = new Map();
    rows.filter(row => row.service === "CREDENCIAMENTO" && predicate(row)).forEach(row => {
      const client = String(row.client || "Cliente não informado").trim() || "Cliente não informado";
      grouped.set(client, (grouped.get(client) || 0) + 1);
    });
    return [...grouped.entries()].map(([client, count]) => ({ client, count }))
      .sort((a, b) => b.count - a.count || a.client.localeCompare(b.client, "pt-BR"));
  }

  function model(processes) {
    const rows = Array.isArray(processes) ? processes : [];
    const cred = rows.filter(row => row.service === "CREDENCIAMENTO");
    const flow = FLOW_LABELS.map(([key, label]) => ({ key, label, count: cred.filter(row => isFlow(row, key)).length, color: COLORS[key] }));
    const awaiting = groupByClient(cred, row => !inactive(row.status) && !completed(row.status) && /AGUARDANDO CONTRATO/.test(normalize(row.status)));
    const negotiation = groupByClient(cred, row => !inactive(row.status) && !completed(row.status) && /EM NEGOCIACAO/.test(normalize(row.status)));
    return { total: cred.length, flow, awaiting, negotiation };
  }

  function barCard(title, subtitle, entries, activeFilter) {
    const width = 760, top = 34, rowHeight = 28, chartHeight = Math.max(100, top + entries.length * rowHeight + 18);
    const left = 220, right = 674, barWidth = right - left, max = Math.max(1, ...entries.map(item => item.count));
    const grid = [0, 0.25, 0.5, 0.75, 1].map(fraction => {
      const x = left + barWidth * fraction;
      const tick = max * fraction, tickLabel = Number.isInteger(tick) ? tick : Number(tick.toFixed(1));
      return `<line x1="${x}" y1="20" x2="${x}" y2="${chartHeight - 8}" stroke="#ffffff12"/><text x="${x}" y="14" text-anchor="middle" class="chart-axis-label">${tickLabel}</text>`;
    }).join("");
    const bars = entries.map((item, index) => {
      const y = top + index * rowHeight;
      const w = item.count ? Math.max(2, item.count / max * barWidth) : 0;
      const selected = activeFilter?.type === "client" && activeFilter.value === item.client;
      const labelLimit = typeof window !== "undefined" && window.innerWidth <= 460 ? 18 : 30;
      const label = item.client.length > labelLimit ? `${item.client.slice(0, labelLimit - 1)}…` : item.client;
      return `<g class="client-chart-row${selected ? " is-selected" : ""}" role="button" tabindex="0" data-visual-filter="client" data-filter-value="${escapeHtml(item.client)}" data-filter-label="Cliente: ${escapeHtml(item.client)}" aria-pressed="${selected}"><title>${escapeHtml(item.client)}: ${item.count} processo(s). Clique para filtrar.</title><rect x="5" y="${y - 12}" width="748" height="25" rx="5" class="chart-row-hit"/><text x="12" y="${y + 4}" class="chart-client-label">${escapeHtml(label)}</text><rect x="${left}" y="${y - 7}" width="${w}" height="14" rx="7" class="chart-bar"/><text x="${Math.min(right + 9, left + w + 10)}" y="${y + 4}" class="chart-value-label">${item.count}</text></g>`;
    }).join("");
    const empty = entries.length ? "" : `<div class="chart-empty">Nenhum processo deste tipo no recorte atual.</div>`;
    return `<article class="panel chart-card"><div class="panel-heading"><div><h3>${title}</h3><p>${subtitle}</p></div><span class="chart-count">${entries.length} cliente(s)</span></div>${empty}<div class="bar-chart-scroll"${entries.length ? "" : " hidden"}><svg class="client-bar-chart" viewBox="0 0 ${width} ${chartHeight}" role="img" aria-label="${title}">${grid}${bars}</svg></div><p class="chart-hint">Clique em uma barra para filtrar por cliente.</p></article>`;
  }

  function arcPath(cx, cy, radius, start, end) {
    const x1 = cx + radius * Math.cos(start), y1 = cy + radius * Math.sin(start);
    const x2 = cx + radius * Math.cos(end), y2 = cy + radius * Math.sin(end);
    const large = end - start > Math.PI ? 1 : 0;
    return `M ${cx} ${cy} L ${x1} ${y1} A ${radius} ${radius} 0 ${large} 1 ${x2} ${y2} Z`;
  }

  function flowCard(chart, activeFilter) {
    const total = chart.flow.reduce((sum, item) => sum + item.count, 0);
    let cursor = -Math.PI / 2;
    const slices = chart.flow.filter(item => item.count > 0).map(item => {
      const fraction = item.count / total, end = cursor + fraction * Math.PI * 2;
      const middle = (cursor + end) / 2, path = fraction >= 0.999999 ? "" : arcPath(145, 119, 89, cursor, end);
      const percent = Math.round(fraction * 100), selected = activeFilter?.type === "flow" && activeFilter.value === item.key;
      const node = fraction >= 0.999999
        ? `<circle cx="145" cy="119" r="89" fill="${item.color}"/>`
        : `<path d="${path}" fill="${item.color}"/>`;
      const label = percent >= 5 ? `<text x="${145 + Math.cos(middle) * 55}" y="${123 + Math.sin(middle) * 55}" class="pie-percent">${percent}%</text>` : "";
      const html = `<g class="pie-slice${selected ? " is-selected" : ""}" role="button" tabindex="0" data-visual-filter="flow" data-filter-value="${item.key}" data-filter-label="Fluxo: ${item.label}" aria-pressed="${selected}"><title>${item.label}: ${item.count} (${percent}%). Clique para filtrar.</title>${node}${label}</g>`;
      cursor = end;
      return html;
    }).join("");
    const legend = chart.flow.map(item => {
      const percent = total ? Math.round(item.count / total * 100) : 0;
      const selected = activeFilter?.type === "flow" && activeFilter.value === item.key;
      return `<button type="button" class="flow-legend-item${selected ? " is-selected" : ""}" data-visual-filter="flow" data-filter-value="${item.key}" data-filter-label="Fluxo: ${item.label}" aria-pressed="${selected}"><i style="--flow-color:${item.color}"></i><span>${item.label}</span><b>${item.count}</b><small>${percent}%</small></button>`;
    }).join("");
    return `<article class="panel chart-card flow-chart-card"><div class="panel-heading"><div><h3>Fluxo operacional · Credenciamento</h3><p>Distribuição dos status no recorte atual</p></div><span class="chart-count">${total} processo(s)</span></div><div class="flow-chart-layout"><svg class="flow-pie-chart" viewBox="0 0 290 240" role="img" aria-label="Gráfico de fluxo operacional do credenciamento">${slices || `<circle cx="145" cy="119" r="89" fill="#ffffff12"/>`}<text x="145" y="116" class="pie-total">${total}</text><text x="145" y="137" class="pie-total-caption">PROCESSOS</text></svg><div class="flow-legend">${legend}</div></div><p class="chart-hint">Clique em uma fatia ou legenda para filtrar a carteira.</p></article>`;
  }

  function renderCredenciamento(processes, activeFilter) {
    const chart = model(processes);
    return `<section class="credential-chart-grid" aria-label="Gráficos de credenciamento">${flowCard(chart, activeFilter)}${barCard("Aguardando contrato × cliente", "Processos aguardando contrato por cliente", chart.awaiting, activeFilter)}${barCard("Em negociação × cliente", "Processos em negociação por cliente", chart.negotiation, activeFilter)}</section>`;
  }

  const api = { model, renderCredenciamento };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.DuarteCharts = api;
})();
