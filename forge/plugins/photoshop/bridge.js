/* BUILD 116 Part 2 — the Photoshop bridge and the round trip, the Workbench's side.
   Home: the switch (Photoshop is driven only while it is on). Art → Review & approve: "Open in Photoshop" on a picture,
   "Paint its colour map" on a 3D model, "Clean cut-out" (the Studio's and Photoshop's side by side). Workshop → Outside
   tools: the round trips (each save comes back by itself while a page is open), his Actions over a folder, Generative
   Expand (asks first: it spends his credits). Nothing here names a game. */
(function () {
'use strict';
const enc = encodeURIComponent;
let B = null, busy = false;
const who = () => { if (!G.identity) { askWho(); return false; } return true; };

async function load() {
  if (busy) return; busy = true;
  try { B = await api('/api/suite/bridge?id=' + enc(gid())); } catch (e) { B = null; }
  busy = false;
  if (B && (B.just_taken || []).length) {
    toast(B.just_taken.length + ' save(s) taken back (' + (B.just_taken[0].line || 'by hand') + ') — new tries in Review & approve', true);
    if (typeof loadReview === 'function' && typeof screen === 'string' && screen === 'review') loadReview();
  }
  paintHome(); paintTools();
}

function switchHtml() {
  if (!B) return '';
  const on = B.switch && B.switch.on, ps = B.photoshop;
  return `<div class="state" style="gap:10px;flex-wrap:wrap"><span class="badge2 ${on ? 'ok' : ''}" style="font-size:14px">${on ? '● ON' : '○ off'}</span>
    <span>${ps ? esc(ps.name) + (ps.exe ? '' : ' — not installed where the forge looks') : 'Photoshop is not in the tool list'}</span>
    <span class="meta">${on ? 'The forge may drive Photoshop. Switch it off before you use Photoshop yourself.' : 'The forge leaves Photoshop alone. "Open in Photoshop" still works: that is you opening a file.'}${B.switch && B.switch.by ? ' · switched by ' + esc(B.switch.by) + ' ' + esc(String(B.switch.at || '').replace('T', ' ').slice(5, 16)) : ''}</span>
    <span style="flex:1"></span><button class="${on ? 'ghost' : 'go'}" id="psb-sw">${on ? 'Switch off' : 'Switch on'}</button></div>
    ${B.windows ? '' : `<div class="meta">${esc(B.windows_note || '')}</div>`}`;
}

function wireSwitch(root) {
  const b = root.querySelector('#psb-sw'); if (!b) return;
  b.onclick = async () => { if (!who()) return; const r = await post('bridge_switch', { game: gid(), on: !(B.switch && B.switch.on) }); toast(r.message, r.ok); load(); };
}

function paintHome() {
  const home = document.getElementById('v-home'); if (!home || !B) return;
  let c = document.getElementById('c-bridge');
  if (!c) { c = document.createElement('div'); c.className = 'card s12'; c.id = 'c-bridge'; home.appendChild(c); }
  const open = (B.open || []).length;
  c.innerHTML = `<h2>Photoshop</h2>${switchHtml()}<div class="meta" style="margin-top:6px">${open ? open + ' picture(s) out for editing by hand — each save comes back as a new try by itself (Workshop → Outside tools).' : 'Nothing out for editing.'}</div>`;
  wireSwitch(c);
}

function rtRows(list) {
  return list.map(r => `<div class="ritem" style="cursor:default"><div style="min-width:0"><div class="t1">${esc(r.kind)} · ${esc(r.ref)} → ${esc(r.tool || '')}</div>
    <div class="t2">${esc(String(r.created || '').replace('T', ' ').slice(5, 16))} · save into <code>${esc(r.work || '')}</code>${(r.taken || []).map(t => ` · <b>${t.error ? '✗' : '✓'} ${esc(t.file)}</b> ${t.error ? esc(t.error) : '→ ' + esc(t.job || t.try || '')}`).join('')}</div></div>
    ${r.state === 'open' ? `<button class="ghost" data-take="${esc(r.id)}">Take back now</button><button class="ghost" data-close="${esc(r.id)}" title="stop watching; nothing is deleted">Done with it</button>` : ''}</div>`).join('');
}

function actionOptions() {
  const sets = ((B.actions || {}).sets) || [];
  return sets.map(s => (s.actions || []).map(a => `<option value="${esc(s.set + '\u0001' + a)}">${esc(s.set)} → ${esc(a)}</option>`).join('')).join('');
}

function paintTools() {
  const body = document.getElementById('t-body'); if (!body || !B) return;
  let c = document.getElementById('t-bridge');
  if (!c) { c = document.createElement('div'); c.id = 't-bridge'; body.parentNode.insertBefore(c, body); }
  const on = B.switch && B.switch.on;
  c.innerHTML = `<div class="card" style="max-width:1600px;margin-bottom:16px"><h2>Photoshop bridge</h2>${switchHtml()}
    <h2 style="margin-top:14px">Out for editing by hand</h2>${(B.open || []).length ? rtRows(B.open) : '<div class="meta">Nothing. Open a picture from Review &amp; approve ("Open in Photoshop").</div>'}
    ${(B.recent || []).length ? `<details><summary class="meta">Finished round trips (${B.recent.length})</summary>${rtRows(B.recent)}</details>` : ''}
    <h2 style="margin-top:14px">Your Actions over a folder</h2>
    <div class="state" style="gap:8px;flex-wrap:wrap"><button class="ghost" id="psb-acts" ${on ? '' : 'disabled title="switch the bridge on first"'}>Read my Actions from Photoshop</button>
      <select id="psb-act" style="min-width:280px">${actionOptions() || '<option value="">— read them first —</option>'}</select>
      <input id="psb-folder" placeholder="folder (inside the forge, e.g. out/some_job)" style="min-width:320px">
      <button class="go" id="psb-run" ${on ? '' : 'disabled'}>Run it on copies</button></div>
    <div class="meta">The folder's pictures are copied first; the Action works on the copies. The results land in Review &amp; approve as one job.${(B.actions || {}).read ? ' Actions read ' + esc(String(B.actions.read).replace('T', ' ').slice(5, 16)) + '.' : ''}</div>
    ${(B.running || []).length ? `<h2 style="margin-top:14px">Started here</h2>${B.running.map(x => `<div class="meta">${esc(x.started.slice(11, 19))} ${esc(x.type)} ${esc(x.name || '')} — <b>${esc(x.state)}</b>${x.job ? ' → ' + esc(x.job) : ''}${x.error ? ' — ' + esc(x.error) : ''}</div>`).join('')}` : ''}
    ${(B.errors || []).length ? `<div class="err">${B.errors.map(esc).join('<br>')}</div>` : ''}</div>`;
  wireSwitch(c);
  c.querySelectorAll('[data-take]').forEach(b => b.onclick = async () => { if (!who()) return; const r = await post('bridge_take', { game: gid(), id: b.dataset.take }); toast(r.message, r.ok); load(); });
  c.querySelectorAll('[data-close]').forEach(b => b.onclick = async () => { if (!who()) return; const r = await post('bridge_close', { game: gid(), id: b.dataset.close }); toast(r.message, r.ok); load(); });
  const ra = c.querySelector('#psb-acts'); if (ra) ra.onclick = async () => { if (!who()) return; toast('Reading your Actions from Photoshop…'); const r = await post('bridge_actions', { game: gid() }); toast(r.message, r.ok); load(); };
  const rr = c.querySelector('#psb-run'); if (rr) rr.onclick = async () => { if (!who()) return;
    const v = (c.querySelector('#psb-act').value || '').split('\u0001'), f = c.querySelector('#psb-folder').value.trim();
    if (v.length < 2 || !f) return toast('Pick an Action and name a folder.', false);
    const r = await post('bridge_run', { game: gid(), type: 'ps_action', name: v[1] + ' over ' + f.split(/[\\/]/).pop(), fields: { set: v[0], action: v[1], folder: f } }); toast(r.message, r.ok); setTimeout(load, 1500); };
}

/* ------------------------------------------------------------- Review & approve: a picture */
function pictureButtons() {
  const card = document.querySelector('#r-detail .card'); if (!card || typeof RV === 'undefined' || !RV.view) return;
  if (card.querySelector('.psb-acts')) return;
  const id = RV.view.id, on = B && B.switch && B.switch.on;
  const d = document.createElement('div'); d.className = 'psb-acts row'; d.style.cssText = 'gap:8px;margin-top:10px;flex-wrap:wrap';
  d.innerHTML = `<button class="go" data-o="photoshop">Open in Photoshop</button>
    ${(B && B.tools || []).filter(t => t.key !== 'photoshop' && t.found).map(t => `<button class="ghost" data-o="${esc(t.key)}">Open in ${esc(t.name)}</button>`).join('')}
    <button class="ghost" data-cut="1" title="the Studio's cut-out (free) and, with the bridge on, Photoshop's Select Subject — side by side in Review">Clean cut-out</button>
    <button class="ghost" data-exp="1" ${on ? '' : 'disabled title="switch the Photoshop bridge on first"'}>Generative Expand…</button>
    <span class="meta">Your edit comes back by itself as a new try beside this one: "edited by you in Photoshop". This one is never touched.</span>`;
  card.appendChild(d);
  d.querySelectorAll('[data-o]').forEach(b => b.onclick = async () => { if (!who()) return; const r = await post('bridge_open', { game: gid(), kind: 'picture', ref: id, tool: b.dataset.o }); toast(r.message, r.ok); load(); });
  d.querySelector('[data-cut]').onclick = async () => { if (!who()) return; const r = await post('bridge_cutout', { game: gid(), source_job: id }); toast(r.message, r.ok); };
  d.querySelector('[data-exp]').onclick = () => { if (!who()) return;
    modal(`<h3>Generative Expand — this spends your Adobe generative credits</h3><p>Photoshop widens the picture online (Firefly). Each run asks you first. The record keeps the feature, the date and your yes. A feature Adobe marks beta is refused.</p>
      <div class="row" style="gap:8px">${['left', 'right', 'top', 'bottom'].map(s => `<label>${s} <input id="px-${s}" type="number" min="0" max="1" step="0.05" value="${s === 'left' || s === 'right' ? 0.25 : 0}" style="width:70px"></label>`).join('')}</div>
      <input id="px-prompt" placeholder="what to fill with (may be empty)">
      <div class="row"><button class="ghost" onclick="closeModal()">Cancel</button><button class="go" id="px-ok">Yes — spend credits and expand</button></div>`);
    $('#px-ok').onclick = async () => { const f = { source_job: id, prompt: $('#px-prompt').value }; ['left', 'right', 'top', 'bottom'].forEach(s => f[s] = parseFloat($('#px-' + s).value) || 0);
      closeModal(); const r = await post('bridge_run', { game: gid(), type: 'ps_expand', credits_yes: true, fields: f }); toast(r.message, r.ok); };
  };
}

/* ------------------------------------------------------------- Review & approve: a 3D model */
function modelButtons() {
  const el = document.getElementById('r-3d'); if (!el) return;
  el.querySelectorAll('button[data-a="approve"][data-t]').forEach(ap => {
    const acts = ap.parentNode; if (acts.querySelector('.psb-paint')) return;
    const tid = ap.dataset.t;
    const tools = [{ key: 'photoshop', name: 'Photoshop' }].concat((B && B.tools || []).filter(t => t.key === 'texturecraft' && t.found));
    tools.forEach(t => { const b = document.createElement('button'); b.className = 'ghost psb-paint'; b.textContent = 'Paint its colour map in ' + t.name;
      b.title = 'A copy of its colour map goes out; your saved paint comes back on a copy of the model, the checks run, and it arrives here as a new try';
      b.onclick = async () => { if (!who()) return; const r = await post('bridge_open', { game: gid(), kind: 'model', ref: tid, tool: t.key }); toast(r.message, r.ok); load(); };
      acts.appendChild(b); });
  });
}

/* ------------------------------------------------------------- keep it current */
const obs = new MutationObserver(() => { pictureButtons(); modelButtons(); });
function watch() {
  ['r-detail', 'r-3d'].forEach(i => { const e = document.getElementById(i); if (e && !e._psb) { e._psb = 1; obs.observe(e, { childList: true, subtree: true }); } });
}
setInterval(() => { watch(); const s = typeof screen === 'string' ? screen : ''; if (document.visibilityState === 'visible' && /^(home|tools|review)$/.test(s)) load(); }, 8000);
setTimeout(() => { watch(); load(); }, 800);
window.bridgeLoad = load;
})();
