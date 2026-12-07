const assert = require("node:assert/strict");
const fs = require("node:fs");
const app = fs.readFileSync("assets/app.js", "utf8");
const css = fs.readFileSync("assets/app.css", "utf8");
const html = fs.readFileSync("painelgeral.html", "utf8");

assert.match(app, /function allOptionsSelected/);
assert.match(app, /data-multi-select-all=/);
assert.match(app, /selectAll=e\.target\.closest\("\[data-multi-select-all\]"\)/);
assert.match(app, /draftMulti\[field\]=all\?\[\]:\[\.\.\.options\]/);
assert.match(app, /data-clear-multi-filter=/);
assert.match(app, /data-timeline-select-all/);
assert.match(app, /syncTimelineSelectAll/);
assert.match(app, /allOptionsSelected\(field,selected,optionMap\)/);

for (const group of ["process", "goal", "inactive"]) {
  assert.ok(css.includes(`data-kpi-group="${group}"`), `estilo do grupo ${group}`);
}
assert.match(app, /"Processos ativos"\s*,\s*"process"/);
assert.match(app, /"Concluídos"\s*,\s*"process"/);
assert.match(app, /"Em andamento"\s*,\s*"process"/);
assert.match(app, /"Metas pendentes"\s*,\s*"goal"/);
assert.match(app, /"Inativos"\s*,\s*"inactive"/);
assert.match(html, /app\.css\?v=20261207\.1/);
assert.match(html, /app\.js\?v=20261207\.1/);

console.log("Grupos de cores, marcação de todos os filtros e cache dos recursos conferidos.");
