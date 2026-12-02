const assert = require('assert');
const fs = require('fs');
const path = require('path');
const metrics = require('../assets/dashboard-metrics.js');

const processes = [
  { client: 'Cliente A', operator: 'Operadora 1', service: 'CREDENCIAMENTO', status: 'EM NEGOCIAÇÃO', lastContact: '2026-11-20', source: 'matriz-a.xlsm' },
  { client: 'Cliente B', operator: 'Operadora 2', service: 'REAJUSTE', status: 'EM ANDAMENTO', lastContact: '2026-11-21', source: 'matriz-b.xlsm' },
];
const quality = [
  { type: 'Revisar responsável', client: 'Cliente A', operator: 'Operadora 1', service: 'CREDENCIAMENTO', status: 'EM NEGOCIAÇÃO', lastContact: '2026-11-20', source: 'matriz-a.xlsm' },
  { type: 'Revisar responsável', client: 'Cliente B', operator: 'Operadora 2', service: 'REAJUSTE', status: 'EM ANDAMENTO', lastContact: '2026-11-21', source: 'matriz-b.xlsm' },
  { type: 'Estrutura incompleta', client: '', operator: '', service: '', status: '', lastContact: '', source: 'matriz geral' },
];
const scoped = metrics.filterQualityRows(quality, [processes[0]]);
assert.deepStrictEqual(scoped.map(row => row.client), ['Cliente A', '']);
assert.strictEqual(metrics.filterProcesses(processes, { multi: { client: ['Cliente B'] } }).length, 1);

const html = fs.readFileSync(path.join(__dirname, '..', 'painelgeral.html'), 'utf8');
const app = fs.readFileSync(path.join(__dirname, '..', 'assets', 'app.js'), 'utf8');
assert.match(html, /id="globalFilters"[\s\S]*?data-multi-filter="client"/);
assert.ok(html.indexOf('id="globalFilters"') < html.indexOf('id="view-resumo"'));
assert.ok(html.indexOf('id="globalFilters"') < html.indexOf('id="view-credenciamento"'));
assert.match(app, /function filteredQuality\(\)/);
assert.match(app, /function renderAttention\(\)[\s\S]*?filteredQuality\(\)/);
assert.match(app, /function renderQuality\(\)\{const all=filteredQuality\(\)/);
assert.match(app, /function renderIndicators\(\)[\s\S]*?rows=filtered\(\)/);
console.log('Filtros globais: Cliente, indicadores e alertas respeitam o recorte em todos os módulos.');
