'use strict';
const $ = id => document.getElementById(id);
const SURE = 0.85;            // OCR words below this are flagged
let doc = null, page = 0, turn = 0, info = null, zoom = 1, found = [];
let tables = [], at = -1, sel = null;   // sel: {r,c,r2,c2} in grid positions
let viewNo = 0, tableNo = 0, statusTimer;

const say = (t, hold) => { clearTimeout(statusTimer); $('status').textContent = t || ''; if (t && !hold) statusTimer = setTimeout(() => $('status').textContent = '', 5000); };
async function api(path, body) {
  let r;
  try {
    r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: body instanceof FormData ? { 'X-Tablelift': '1' } : { 'X-Tablelift': '1', 'Content-Type': 'application/json' }, body: body instanceof FormData ? body : JSON.stringify(body) });
  } catch { throw new Error('Tablelift has stopped. Start it again from the terminal.'); }
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw Object.assign(new Error(e.error || 'Something went wrong.'), e); }
  return r;
}
const guard = f => async (...a) => { try { return await f(...a); } catch (e) { say(e.message); } };
const table = () => tables[at];
const where = () => ({ id: doc.id, page, turn, ocr: $('ocr').checked });
const sameView = v => doc && v && v.id === doc.id && v.page === page && v.turn === turn && v.ocr === $('ocr').checked;

// ---------- opening ----------
const openFile = guard(async (file, password) => {
  if (!file) return;
  if (tables.some(t => t.edited || !t.saved) && tables.length && !password && !confirm('Open another PDF? Tables you have not saved will be lost.')) return;
  say('Opening…', true);
  const f = new FormData(); f.append('file', file); if (password) f.append('password', password);
  try { start(await (await api('/api/open', f)).json()); }
  catch (e) {
    if (!e.password) throw e;
    say(''); $('pwtext').textContent = password ? 'That password did not work. Try again.' : 'This PDF needs a password.';
    $('pwin').value = ''; $('pw').returnValue = 'no'; $('pw').showModal();
    $('pw').onclose = () => { if ($('pw').returnValue === 'ok' && $('pwin').value) openFile(file, $('pwin').value); };
  }
});
function start(d) {
  doc = d; page = 0; turn = 0; tables = []; at = -1; sel = null; tableNo = 0; $('ocr').checked = false;
  $('name').textContent = d.name; $('name').title = d.name; $('pages').textContent = 'of ' + d.pages; $('pageno').max = d.pages;
  $('pagebar').hidden = false; $('drop').hidden = true; say(''); drawTables(); show(true);
}
const show = guard(async fit => {
  const me = ++viewNo, v = where(), q = new URLSearchParams({ ...v, ocr: v.ocr ? 1 : 0 });
  found = []; $('pageno').value = page + 1; $('prev').disabled = page === 0; $('next').disabled = page === doc.pages - 1;
  say('Loading page…', true);
  const i = await (await api('/api/page?' + q)).json();
  if (me !== viewNo) return;
  info = i; $('img').src = '/api/page.png?' + q; await $('img').decode().catch(() => {});
  if (me !== viewNo) return;
  $('sheet').hidden = false; if (fit) fitPage(); else resize();
  say(info.scanned ? 'This page is a picture. Text will be read with OCR, which takes a few seconds.' : ''); marks();
});
const fitPage = () => { zoom = Math.max(.1, ($('left').clientWidth - 30) / info.w); resize(); };
const resize = () => { $('sheet').style.width = Math.round(info.w * zoom) + 'px'; };
const zoomBy = k => { if (info) { zoom = Math.min(3, Math.max(.1, zoom * k)); resize(); } };
const go = n => { if (doc && n >= 0 && n < doc.pages && n !== page) { page = n; show(); } else if (doc) $('pageno').value = page + 1; };

// ---------- marks on the page ----------
function mark(b, cls) {
  const d = document.createElement('div'), p = v => 100 * v + '%';
  d.className = cls; Object.assign(d.style, { left: p(b[0] / info.w), top: p(b[1] / info.h), width: p((b[2] - b[0]) / info.w), height: p((b[3] - b[1]) / info.h) });
  $('marks').append(d); return d;
}
function marks() {
  $('marks').textContent = ''; if (!info) return;
  tables.forEach((t, i) => t.parts.forEach(p => { if (sameView(p.view)) mark(p.area, i === at ? 'this' : 'other'); }));
  found.forEach((b, i) => {
    const d = mark(b, 'found'), k = document.createElement('button'); k.textContent = 'Extract'; d.append(k);
    d.onpointerdown = e => e.stopPropagation();
    d.onclick = () => { found.splice(i, 1); take(b); };
  });
  const c = table() && sel && cellAt(sel.r, sel.c);
  if (c && c.view && sameView(c.view) && c.box[2] > c.box[0]) {
    const m = mark([c.box[0] - 4, c.box[1] - 3, c.box[2] + 4, c.box[3] + 3], 'cell');
    const a = m.getBoundingClientRect(), b = $('left').getBoundingClientRect();
    if (a.top < b.top || a.bottom > b.bottom || a.left < b.left || a.right > b.right) m.scrollIntoView({ block: 'center', inline: 'nearest' });
  }
}
let drag = null;
const spot = e => { const b = $('sheet').getBoundingClientRect(); return [Math.min(info.w, Math.max(0, (e.clientX - b.left) / b.width * info.w)), Math.min(info.h, Math.max(0, (e.clientY - b.top) / b.height * info.h))]; };
$('sheet').onpointerdown = e => { if (e.button || !info) return; e.preventDefault(); commit(); $('sheet').setPointerCapture(e.pointerId); drag = { a: spot(e), el: mark([0, 0, 0, 0], 'this') }; };
$('sheet').onpointermove = e => { if (!drag) return; const b = spot(e), a = drag.a; drag.box = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]; drag.el.remove(); drag.el = mark(drag.box, 'this'); };
$('sheet').onpointerup = () => { const b = drag && drag.box; drag = null; marks(); if (b && b[2] - b[0] > 20 && b[3] - b[1] > 10) take(b); };
$('sheet').onpointercancel = () => { drag = null; marks(); };

// ---------- extracting ----------
async function read(view, area, method) {
  say(info && info.scanned ? 'Reading the scan…' : 'Reading the table…', true);
  const r = await (await api('/api/extract', { ...view, area, method })).json();
  r.cells.forEach(c => c.view = view); say(''); return r;
}
const take = guard(async area => {
  commit(); const view = where(), d = doc;
  try {
    const r = await read(view, area, 'auto'); if (doc !== d) return;
    tables.push({ name: 'Table ' + ++tableNo, method: 'auto', used: r.method, rows: r.rows, cols: r.cols, cells: r.cells, parts: [{ view, area }], past: [] });
    at = tables.length - 1; sel = null; drawTables();
  } finally { marks(); }
});
$('method').onchange = guard(async () => {
  const t = table(), m = $('method').value;
  try {
    const r = await read(t.parts[0].view, t.parts[0].area, m);
    remember(t); Object.assign(t, { method: m, used: r.method, rows: r.rows, cols: r.cols, cells: r.cells }); sel = null;
  } finally { if (tables[at]) drawTables(); }
});
$('find').onclick = guard(async () => {
  const me = viewNo; say(info.scanned ? 'Reading the scan and looking for tables…' : 'Looking for tables…', true); $('find').disabled = true;
  try {
    const r = await (await api('/api/detect', where())).json(); if (me !== viewNo) return;
    found = r.areas; marks(); say(found.length ? 'Click a dashed box to extract it, or draw your own.' : 'No tables found automatically. Drag a box around one.');
  } finally { $('find').disabled = false; }
});

// ---------- table model ----------
const cellAt = (r, c, t = table()) => t.cells.find(x => x.r <= r && r < x.r + x.rs && x.c <= c && c < x.c + x.cs);
const blank = (r, c) => ({ r, c, rs: 1, cs: 1, text: '', box: [0, 0, 0, 0], conf: 1 });
const state = t => JSON.stringify([t.rows, t.cols, t.cells, t.method, t.used, t.parts]);
function remember(t) { t.past.push(state(t)); if (t.past.length > 100) t.past.shift(); t.edited = true; t.saved = false; }
function undo() { commit(); const t = table(); if (!t || !t.past.length) return; [t.rows, t.cols, t.cells, t.method, t.used, t.parts] = JSON.parse(t.past.pop()); if (sel && (sel.r2 >= t.rows || sel.c2 >= t.cols)) sel = null; t.saved = false; drawTables(); }
const joined = (a, b) => { const o = { ...a }; if (b.text) { o.text = a.text ? a.text + '\n' + b.text : b.text; o.conf = Math.min(a.conf, b.conf); if (!a.text) { o.box = b.box; o.view = b.view; } else if (b.view && a.view && b.view.page === a.view.page) o.box = [0, 1].map(i => Math.min(a.box[i], b.box[i])).concat([2, 3].map(i => Math.max(a.box[i], b.box[i]))); } return o; };
// rows and columns work the same way: p/s are the position and span fields along the line, q/u across it
const AX = { row: ['r', 'rs', 'rows', 'c', 'cs', 'cols'], col: ['c', 'cs', 'cols', 'r', 'rs', 'rows'] };
function drop(t, ax, k) {
  const [p, s, n] = AX[ax];
  t.cells = t.cells.flatMap(x => { const y = { ...x }; if (x[p] <= k && k < x[p] + x[s]) y[s]--; else if (x[p] > k) y[p]--; return y[s] ? [y] : []; }); t[n]--;
}
function insert(t, ax, k) {   // new line at position k
  const [p, s, n, q, u, m] = AX[ax], open = new Set([...Array(t[m]).keys()]);
  t.cells.forEach(x => { if (x[p] >= k) x[p]++; else if (x[p] + x[s] > k) { x[s]++; for (let i = 0; i < x[u]; i++) open.delete(x[q] + i); } });
  open.forEach(i => t.cells.push(ax === 'row' ? blank(k, i) : blank(i, k))); t[n]++;
}
function fold(t, ax, k) {     // line k goes into line k-1
  const [p, , , q] = AX[ax];
  t.cells.filter(x => x[p] === k && x.text).forEach(x => {
    const up = ax === 'row' ? cellAt(k - 1, x[q], t) : cellAt(x[q], k - 1, t); Object.assign(up, joined(up, x)); x.text = '';
    if (x[AX[ax][1]] > 1) x.text = '';
  });
  drop(t, ax, k);
}
function split(t, x) { for (let r = x.r; r < x.r + x.rs; r++) for (let c = x.c; c < x.c + x.cs; c++) if (r !== x.r || c !== x.c) t.cells.push(blank(r, c)); x.rs = x.cs = 1; }
function box(t) {             // selection grown to whole merged cells
  let b = { ...sel }, more = true;
  while (more) { more = false; for (const x of t.cells) if (x.r <= b.r2 && x.r + x.rs > b.r && x.c <= b.c2 && x.c + x.cs > b.c) { const n = { r: Math.min(b.r, x.r), c: Math.min(b.c, x.c), r2: Math.max(b.r2, x.r + x.rs - 1), c2: Math.max(b.c2, x.c + x.cs - 1) }; if (n.r !== b.r || n.c !== b.c || n.r2 !== b.r2 || n.c2 !== b.c2) { b = n; more = true; } } }
  return b;
}
const norm = s => ({ r: Math.min(s.r, s.r2), c: Math.min(s.c, s.c2), r2: Math.max(s.r, s.r2), c2: Math.max(s.c, s.c2) });
const acts = {
  rowAdd: (t, b) => insert(t, 'row', b.r2 + 1), colAdd: (t, b) => insert(t, 'col', b.c2 + 1),
  rowDel: (t, b) => { for (let k = b.r2; k >= b.r; k--) drop(t, 'row', k); }, colDel: (t, b) => { for (let k = b.c2; k >= b.c; k--) drop(t, 'col', k); },
  rowUp: (t, b) => { for (let k = b.r2; k >= Math.max(1, b.r === b.r2 ? b.r : b.r + 1); k--) fold(t, 'row', k); },
  colLeft: (t, b) => { for (let k = b.c2; k >= Math.max(1, b.c === b.c2 ? b.c : b.c + 1); k--) fold(t, 'col', k); },
  merge: (t, b) => { b = box(t); const inn = x => x.r >= b.r && x.r <= b.r2 && x.c >= b.c && x.c <= b.c2, g = t.cells.filter(inn).sort((x, y) => x.r - y.r || x.c - y.c); t.cells = t.cells.filter(x => !inn(x)); t.cells.push({ ...g.reduce(joined), r: b.r, c: b.c, rs: b.r2 - b.r + 1, cs: b.c2 - b.c + 1 }); },
  split: (t, b) => t.cells.filter(x => (x.rs > 1 || x.cs > 1) && x.r <= b.r2 && x.r + x.rs > b.r && x.c <= b.c2 && x.c + x.cs > b.c).forEach(x => split(t, x)),
};
document.querySelectorAll('[data-do]').forEach(k => k.onclick = () => {
  commit(); const t = table(), a = k.dataset.do; if (!t) return;
  if (!sel) return say('Click a cell first.');
  const b = norm(sel);
  if ((a === 'rowDel' && b.r2 - b.r + 1 >= t.rows) || (a === 'colDel' && b.c2 - b.c + 1 >= t.cols)) return say('To delete everything, use Remove table.');
  if ((a === 'rowUp' && b.r2 === 0) || (a === 'colLeft' && b.c2 === 0)) return say('There is nothing before it to join to.');
  remember(t); acts[a](t, b);
  const r = Math.min(a === 'rowUp' && b.r === b.r2 ? b.r - 1 : b.r, t.rows - 1), c = Math.min(a === 'colLeft' && b.c === b.c2 ? b.c - 1 : b.c, t.cols - 1);
  sel = { r, c, r2: r, c2: c }; drawTables();
});
$('stack').onclick = () => {
  commit(); if (at < 1) return;
  const a = tables[at - 1], b = tables[at], row = (t, r) => [...Array(t.cols).keys()].map(c => (cellAt(r, c, t) || {}).text).join('|').replace(/\s+/g, ' ');
  const uneven = a.cols !== b.cols; remember(a); let cells = JSON.parse(JSON.stringify(b.cells)), rows = b.rows, head = '';
  if (rows > 1 && row(a, 0) === row(b, 0)) { const t = { rows, cols: b.cols, cells }; drop(t, 'row', 0); cells = t.cells; rows = t.rows; head = ' The repeated heading row was left out.'; }
  while (a.cols < b.cols) insert(a, 'col', a.cols);
  cells.forEach(x => x.r += a.rows); a.cells.push(...cells);
  for (let r = a.rows; r < a.rows + rows; r++) for (let c = b.cols; c < a.cols; c++) a.cells.push(blank(r, c));
  a.rows += rows; a.parts = a.parts.concat(b.parts); tables.splice(at, 1); at--; sel = null; drawTables();
  say((uneven ? 'Added, but the two parts had different numbers of columns. Please check it.' : 'Added.') + head);
};

// ---------- drawing the table ----------
function drawTables() {
  const t = table(); $('tabs').textContent = '';
  tables.forEach((x, i) => { const b = document.createElement('button'); b.role = 'tab'; b.textContent = x.name; b.setAttribute('aria-selected', i === at); b.onclick = () => { commit(); at = i; sel = null; drawTables(); const v = x.parts[0].view; if (!sameView(v)) goView(v); }; $('tabs').append(b); });
  $('work').hidden = !t; $('empty').hidden = !!t; if (!t) return marks();
  $('method').value = t.method; $('method').disabled = t.parts.length > 1;
  $('used').textContent = t.method === 'auto' ? 'chose ' + { ai: 'AI layout', lines: 'ruled lines', simple: 'text alignment' }[t.used] : '';
  $('undo').disabled = !t.past.length; $('stack').disabled = at < 1;
  const g = $('grid'), body = document.createElement('tbody'); g.textContent = '';
  for (let r = 0; r < t.rows; r++) {
    const tr = body.insertRow();
    t.cells.filter(x => x.r === r).sort((a, b) => a.c - b.c).forEach(x => { const d = tr.insertCell(); d.rowSpan = x.rs; d.colSpan = x.cs; d.textContent = x.text; d.dataset.r = x.r; d.dataset.c = x.c; if (x.conf < SURE) { d.classList.add('unsure'); d.title = 'OCR was not sure about this'; } });
  }
  g.append(body); const n = t.cells.filter(x => x.conf < SURE).length;
  $('unsure').hidden = !n; $('unsure').textContent = n === 1 ? '1 cell to check' : n + ' cells to check'; paint();
}
function goView(v) { if (v.id !== doc.id) return; page = v.page; turn = v.turn; $('ocr').checked = v.ocr; show(); }
function paint() {
  const b = sel && norm(sel), cur = sel && cellAt(sel.r, sel.c);
  $('grid').querySelectorAll('td').forEach(d => {
    const x = cellAt(+d.dataset.r, +d.dataset.c);
    d.classList.toggle('sel', !!b && x.r <= b.r2 && x.r + x.rs > b.r && x.c <= b.c2 && x.c + x.cs > b.c); d.classList.toggle('cur', !!b && x === cur);
    if (x === cur && document.activeElement !== $('pageno')) d.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
  if (cur && cur.view && cur.box[2] > cur.box[0] && !sameView(cur.view)) goView(cur.view); else marks();
}
const pick = (r, c, grow) => { const t = table(); r = Math.min(t.rows - 1, Math.max(0, r)); c = Math.min(t.cols - 1, Math.max(0, c)); if (grow && sel) { sel.r2 = r; sel.c2 = c; } else { const x = cellAt(r, c); sel = { r: x.r, c: x.c, r2: x.r, c2: x.c }; } paint(); };
let editing = null;
function edit(first) {
  const x = sel && cellAt(sel.r, sel.c); if (!x) return; const d = $('grid').querySelector(`td[data-r="${x.r}"][data-c="${x.c}"]`), i = document.createElement('textarea');
  i.value = first === undefined ? x.text : first; i.rows = Math.max(1, i.value.split('\n').length); i.setAttribute('aria-label', 'Cell text'); d.textContent = ''; d.append(i); editing = { x, i }; i.focus(); i.setSelectionRange(i.value.length, i.value.length); i.onblur = () => commit();
}
function commit(cancel) {
  if (!editing) return; const { x, i } = editing; editing = null; i.onblur = null;
  if (!cancel && (i.value !== x.text || x.conf < SURE)) { remember(table()); x.text = i.value; x.conf = 1; } drawTables();
}
$('grid').onpointerdown = e => { const d = e.target.closest('td'); if (!d || e.target.tagName === 'TEXTAREA') return; const r = +d.dataset.r, c = +d.dataset.c; e.preventDefault(); commit(); pick(r, c, e.shiftKey); $('grid').focus({ preventScroll: true }); };
$('grid').onpointermove = e => { if (e.buttons !== 1 || editing) return; const d = document.elementFromPoint(e.clientX, e.clientY)?.closest('#grid td'); if (d && sel && (sel.r2 !== +d.dataset.r || sel.c2 !== +d.dataset.c) && cellAt(sel.r, sel.c) !== cellAt(+d.dataset.r, +d.dataset.c)) pick(+d.dataset.r, +d.dataset.c, true); };
$('grid').ondblclick = e => { if (e.target.closest('td') && !editing) edit(); };
$('grid').onkeydown = e => {
  const t = table();
  if (editing) {
    if (e.key === 'Escape') { commit(true); $('grid').focus(); }
    else if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && !e.isComposing)) { e.preventDefault(); const x = editing.x; commit(); $('grid').focus(); e.key === 'Tab' ? pick(x.r, e.shiftKey ? x.c - 1 : x.c + x.cs) : pick(x.r + x.rs, x.c); }
    return;
  }
  if ((e.ctrlKey || e.metaKey) || e.altKey || !t) return;
  const go = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
  if (go) { e.preventDefault(); if (!sel) return pick(0, 0); const x = cellAt(sel.r, sel.c); if (e.shiftKey) pick(sel.r2 + go[0], sel.c2 + go[1], true); else pick(go[0] > 0 ? x.r + x.rs : x.r + go[0], go[1] > 0 ? x.c + x.cs : x.c + go[1]); }
  else if (!sel) return;
  else if (e.key === 'Enter' || e.key === 'F2') { e.preventDefault(); edit(); }
  else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); remember(t); const b = norm(sel); t.cells.forEach(x => { if (x.r <= b.r2 && x.r + x.rs > b.r && x.c <= b.c2 && x.c + x.cs > b.c) { x.text = ''; x.conf = 1; } }); drawTables(); }
  else if (e.key.length === 1) { e.preventDefault(); edit(e.key); }
};
$('unsure').onclick = () => { commit(); const t = table(), l = t.cells.filter(x => x.conf < SURE).sort((a, b) => a.r - b.r || a.c - b.c); if (!l.length) return; const n = l.find(x => sel && (x.r > sel.r || (x.r === sel.r && x.c > sel.c))) || l[0]; pick(n.r, n.c); $('grid').focus(); say('Compare it with the page. Press Enter twice if it is right, or type to fix it.'); };

// ---------- saving ----------
const save = kind => guard(async () => {
  commit(); const list = $('all').checked ? tables : [table()];
  const r = await api('/api/export', { kind, name: doc.name, numbers: $('numbers').checked, tables: list.map(t => ({ name: t.name, rows: t.rows, cols: t.cols, cells: t.cells.map(({ r, c, rs, cs, text }) => ({ r, c, rs, cs, text })) })) });
  const a = document.createElement('a'), u = URL.createObjectURL(await r.blob()); a.href = u; a.download = r.headers.get('X-Filename'); a.click(); setTimeout(() => URL.revokeObjectURL(u), 10000);
  list.forEach(t => { t.saved = true; t.edited = false; }); const n = list.reduce((s, t) => s + t.cells.filter(x => x.conf < SURE).length, 0); say('Saved ' + a.download + '.' + (n ? ` ${n} cell${n > 1 ? 's' : ''} still flagged to check.` : ''));
});
$('csv').onclick = save('csv'); $('xlsx').onclick = save('xlsx');

// ---------- the rest ----------
$('open').onclick = $('drop').onclick = () => $('file').click();
$('file').onchange = () => { const f = $('file').files[0]; $('file').value = ''; openFile(f); };
addEventListener('dragover', e => { e.preventDefault(); $('left').classList.add('over'); }); addEventListener('dragleave', e => { if (!e.relatedTarget) $('left').classList.remove('over'); });
addEventListener('drop', e => { e.preventDefault(); $('left').classList.remove('over'); openFile(e.dataTransfer.files[0]); });
$('prev').onclick = () => go(page - 1); $('next').onclick = () => go(page + 1); $('pageno').onchange = () => go(Math.round(+$('pageno').value) - 1);
$('in').onclick = () => zoomBy(1.25); $('out').onclick = () => zoomBy(.8); $('fit').onclick = () => info && fitPage();
$('turn').onclick = () => { turn = (turn + 1) % 4; show(true); }; $('ocr').onchange = () => show();
$('undo').onclick = undo; $('remove').onclick = () => { commit(); if (table().edited && !confirm('Remove this table and your changes to it?')) return; tables.splice(at, 1); at = Math.min(at, tables.length - 1); sel = null; drawTables(); };
addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z' && !editing && !/INPUT/.test(e.target.tagName)) { e.preventDefault(); undo(); } });
$('split').onpointerdown = e => { $('split').setPointerCapture(e.pointerId); $('split').onpointermove = m => { $('left').style.flexBasis = Math.min(80, Math.max(20, 100 * m.clientX / innerWidth)) + '%'; }; $('split').onpointerup = () => $('split').onpointermove = null; };
addEventListener('beforeunload', e => { if (tables.some(t => !t.saved)) e.preventDefault(); });
guard(async () => { const l = await (await api('/api/recent')).json(); if (l.length) start(l[0]); })();
