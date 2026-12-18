"use strict";
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const hex = (v, n = 8) => '0x' + (v >>> 0).toString(16).toUpperCase().padStart(n, '0');

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} :
    {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}
function log(text, ok = true) {
  const el = $('#log');
  el.textContent += (el.textContent ? '\n' : '') + String(text).trim();
  el.scrollTop = 1e9;
  const last = String(text).trim().split('\n').pop();
  $('#logLast').textContent = last;
  $('#logLast').style.color = ok ? '' : 'var(--bad)';
  if (!ok) openLog(true);
}
function openLog(v) { $('#log').classList.toggle('open', v); $('#logArrow').innerHTML = v ? '&#9662;' : '&#9656;'; }
$('#logbar').onclick = () => openLog(!$('#log').classList.contains('open'));
async function act(fn) { try { return await fn(); } catch (e) { log(e.message, false); } }
function store(k, v) { try { if (v === undefined) return localStorage.getItem('jse.' + k); localStorage.setItem('jse.' + k, v); } catch (e) { return null; } }
function loadImage(src) { return new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = src; }); }
function checker(ctx, w, h, z) {
  for (let y = 0; y < h; y += 8) for (let x = 0; x < w; x += 8) {
    ctx.fillStyle = ((x + y) / 8) % 2 ? '#2a2f3a' : '#232731'; ctx.fillRect(x * z, y * z, 8 * z, 8 * z);
  }
}

const App = {
  state: null, view: 'sprites', views: {},
  register(name, v) { this.views[name] = v; },
  dirtyChanged() {
    document.querySelectorAll('#tabs button').forEach(b => {
      const v = this.views[b.dataset.view];
      b.querySelector('.dot').hidden = !(v && v.isDirty());
    });
  },
  anyDirty() { return Object.values(this.views).some(v => v.isDirty()); },
  async saveAll() { for (const v of Object.values(this.views)) if (v.isDirty()) await v.save(); },
  show(name) {
    this.view = name; store('view', name);
    document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('active', b.dataset.view === name));
    document.querySelectorAll('.view').forEach(s => s.classList.toggle('active', s.id === 'v-' + name));
    const v = this.views[name]; if (v && v.shown) v.shown();
  },
  async start() {
    try {
      this.state = await api('/api/state');
    } catch (e) { log(e.message, false); return; }
    $('#batBtn').disabled = $('#buildTestBtn').disabled = !this.state.windows;
    if (!this.state.windows) $('#batBtn').title = $('#buildTestBtn').title = 'build.bat only runs on Windows';
    document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => this.show(b.dataset.view));
    for (const v of Object.values(this.views)) await act(() => v.init(this.state));
    this.show(store('view') || 'sprites');
  },
};

window.addEventListener('beforeunload', e => { if (App.anyDirty()) { e.preventDefault(); e.returnValue = ''; } });
window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault(); const v = App.views[App.view]; if (v) act(() => v.save());
    return;
  }
  const v = App.views[App.view]; if (v && v.key) v.key(e);
});

function askVersion() {
  return new Promise(resolve => {
    const dlg = $('#verDlg'), inp = $('#verIn');
    inp.value = App.state.version || ''; $('#verErr').textContent = '';
    const done = v => { dlg.close(); resolve(v); };
    const ok = () => {
      const v = inp.value.trim().replace(/^v/i, '');
      if (!/^\d{1,2}\.\d{1,2}\.\d{1,2}$/.test(v)) { $('#verErr').textContent = 'Use three numbers of 0 to 99 with dots between them, like 1.0.7.'; return; }
      done(v);
    };
    $('#verOk').onclick = ok; $('#verCancel').onclick = () => done(null);
    inp.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); ok(); } };
    dlg.oncancel = e => { e.preventDefault(); done(null); };
    dlg.showModal(); inp.select();
  });
}
async function runBuild(test) {
  const version = await askVersion();
  if (!version) return;
  await App.saveAll();
  const btn = test ? $('#buildTestBtn') : $('#batBtn'), label = btn.innerHTML;
  btn.disabled = true; btn.textContent = 'Building...';
  try {
    const r = await api(test ? '/api/buildtest' : '/api/buildbat', {version});
    App.state.version = version;
    log(r.log, r.ok); openLog(true);
    if (!r.ok) log('Build failed - read the output above (the first error is usually the real one).', false);
  } finally { btn.disabled = false; btn.innerHTML = label; }
}
$('#buildTestBtn').onclick = () => act(() => runBuild(true));
$('#batBtn').onclick = () => act(() => runBuild(false));
$('#romBtn').onclick = () => act(async () => log((await api('/api/launch', {})).log));
// ----------------------------------------------------------------- settings
function showProject(pr) {
  if (!pr) return;
  const st = App.state.settings || {};
  let h = '';
  if (pr.romProblem) h = `<span class="bad">${esc(pr.romProblem)}</span>`;
  else h = `<span class="ok">Using ${esc(pr.rom)}</span>` + (st.rom ? '' : ' (found automatically)');
  if (pr.romWarning) h += `<br><span class="warn">${esc(pr.romWarning)}</span>`;
  $('#setRomInfo').innerHTML = h;
  $('#setTblInfo').innerHTML = pr.tblMixed.length
    ? `<span class="warn">The script files use different tables: ${esc(pr.tblMixed.join('; '))}. Saving puts them all on the table above.</span>`
    : `The script files use <b>${esc(pr.tbl)}</b>.`;
}
async function browseInto(kind, input) {
  const r = await api('/api/browse', {kind, current: input.value.trim()});
  if (r.path) input.value = r.path;
}
$('#settingsBtn').onclick = () => {
  const st = App.state.settings || {}, pr = App.state.project || {};
  $('#setEmu').value = st.emulator || '';
  $('#setArmor').checked = !!st.armorFix;
  $('#setRom').value = st.rom || pr.rom || '';
  $('#setTbl').value = pr.tbl || '';
  const meta = App.views.script && App.views.script.meta && App.views.script.meta();
  $('#setFree').textContent = meta && meta.freeCodes && meta.freeCodes.length
    ? 'Free codes in your current table: ' + codeRanges(meta.freeCodes) + '.' : '';
  showProject(pr);
  $('#setDlg').showModal();
};
function codeRanges(codes) {
  const out = []; let a = null, b = null;
  const h = v => v.toString(16).toUpperCase().padStart(2, '0');
  for (const c of codes.concat([null])) {
    if (c !== null && b !== null && c === b + 1) { b = c; continue; }
    if (a !== null) out.push(a === b ? h(a) : h(a) + '-' + h(b));
    a = b = c;
  }
  return out.join(', ');
}
$('#setRomBrowse').onclick = () => act(() => browseInto('rom', $('#setRom')));
$('#setTblBrowse').onclick = () => act(() => browseInto('tbl', $('#setTbl')));
$('#setEmuBrowse').onclick = () => act(() => browseInto('emulator', $('#setEmu')));
$('#setCancel').onclick = () => $('#setDlg').close();
$('#setOk').onclick = () => act(async () => {
  const oldTbl = (App.state.project || {}).tbl;
  const r = await api('/api/settings', {emulator: $('#setEmu').value.trim(), armorFix: $('#setArmor').checked, rom: $('#setRom').value.trim(), tbl: $('#setTbl').value.trim()});
  App.state.settings = r.settings; App.state.project = r.project; log(r.log, r.ok); $('#setDlg').close();
  for (const v of Object.values(App.views)) if (v.settingsChanged) await act(() => v.settingsChanged(r.project, oldTbl));
});
