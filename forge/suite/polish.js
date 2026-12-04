// Art → Polish (BUILD 108 Part 5): every found model, rule-built thing and stand-in the game shows today — the 10% our own
// art replaces last. A priority (1 first … 5) and "keep the found one" per line; overnight generation works down it.
// Uses the shell's helpers (api, post, toast, esc, gid). Names no game.
(function () {
'use strict';
const css = `
#v-polish{max-width:1500px}
.po-top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 12px;font-size:13px;color:var(--dim)}
.po-chip{border-radius:999px;padding:2px 10px;border:1px solid var(--kc);color:var(--kc);font-size:12px}
.po-place{margin:16px 0 6px;font-size:14px;font-weight:650;color:#f0b040}
.po-row{display:grid;grid-template-columns:70px 1.2fr 2fr 110px 1.4fr 1.6fr 150px;gap:8px;align-items:center;background:var(--panel);
  border:1px solid var(--line);border-left:4px solid var(--kc,#555);border-radius:8px;padding:6px 9px;margin:0 0 5px;font-size:12.5px}
.po-row select{font:inherit;font-size:12px;background:#121217;color:var(--ink);border:1px solid var(--line);border-radius:6px}
.po-id{font-family:ui-monospace,Consolas,monospace;font-size:11.5px;color:var(--faint)}
.po-btn{font:inherit;font-size:12px;border:1px solid var(--line);border-radius:7px;padding:3px 9px;background:var(--panel2);color:var(--ink);cursor:pointer}
.po-btn:hover{border-color:var(--accent)}
`;
const KC = {'found': '#7ab8ff', 'rule-built': '#3fbf6f', 'stand-in': '#f0b040'};
let styled = false;
async function load() {
  const v = document.getElementById('v-polish');
  if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
  v.innerHTML = '<p style="color:var(--dim)">Reading the polish list…</p>';
  let d; try { d = await api('/api/suite/polish?id=' + encodeURIComponent(gid())); } catch (e) { v.innerHTML = '<p>' + esc(e) + '</p>'; return; }
  const c = d.counts || {};
  let h = `<div class="po-top"><b style="color:var(--ink)">Polish list</b>
    <span class="po-chip" style="--kc:${KC.found}">${c.found || 0} found</span>
    <span class="po-chip" style="--kc:${KC['rule-built']}">${c['rule-built'] || 0} rule-built</span>
    <span class="po-chip" style="--kc:${KC['stand-in']}">${c['stand-in'] || 0} stand-ins</span>
    <span>${c.kept || 0} kept as found · written ${esc((d.written || '').replace('T', ' ').slice(0, 16))}</span>
    <button class="po-btn" id="po-again">Write it again</button></div>
    <p style="font-size:12.5px;color:var(--dim);margin:0 0 8px">What the game shows today that isn't its own made model yet. Overnight generation works down this list, priority 1 first. "Keep" takes a line off: the found one stays.</p>`;
  const by = {};
  (d.lines || []).forEach(l => (by[l.where] = by[l.where] || []).push(l));
  Object.keys(by).forEach(place => {
    h += `<div class="po-place">${esc(place)}</div>`;
    by[place].forEach(l => {
      h += `<div class="po-row" style="--kc:${KC[l.how] || '#555'}">
        <select data-pri="${esc(l.id)}">${[1, 2, 3, 4, 5].map(n => `<option ${n === l.priority ? 'selected' : ''}>${n}</option>`).join('')}</select>
        <div><div>${esc(l.what)}</div><div class="po-id">${esc(l.id)}</div></div>
        <div>${esc(l.why)}</div>
        <div><span class="po-chip" style="--kc:${KC[l.how] || '#555'}">${esc(l.how)}</span></div>
        <div>${esc(l.status)}</div>
        <div class="po-id">${esc(l.source)} · ${esc(l.licence)}</div>
        <div><button class="po-btn" data-keep="${esc(l.id)}">Keep the found one</button></div></div>`;
    });
  });
  if (!(d.lines || []).length) h += '<p>Nothing on the polish list.</p>';
  v.innerHTML = h;
  v.querySelector('#po-again').onclick = async () => { const r = await post('polish_write', {game: gid()}); toast(r.message, r.ok); load(); };
  v.querySelectorAll('[data-pri]').forEach(s => s.onchange = async () => {
    const r = await post('polish_choose', {game: gid(), id: s.dataset.pri, priority: +s.value}); toast(r.message, r.ok);
  });
  v.querySelectorAll('[data-keep]').forEach(b => b.onclick = async () => {
    const r = await post('polish_choose', {game: gid(), id: b.dataset.keep, keep: true}); toast(r.message, r.ok); load();
  });
}
window.loadPolish = load;
})();
