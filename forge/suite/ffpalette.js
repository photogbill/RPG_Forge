// Art → Filter Forge palette (BUILD 116 Part 1): one small render of every texture filter installed, by category, with a
// search box — and a tick beside each to try it as a full material (every channel, one ff_channels job, signed, at the
// back of the art queue). A filter is judged by its picture, never its name. The work is forge/materials/ffpalette.py.
// Uses the shell's helpers (api, post, toast, esc, gid). Names no game.
(function () {
'use strict';
const css = `
#v-ffpalette{max-width:1600px}
.fp-top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px;font-size:13px;color:var(--dim)}
.fp-top input[type=search]{width:340px;padding:6px 9px;font:inherit;background:#121217;color:var(--ink);border:1px solid var(--line);border-radius:7px}
.fp-top select{font:inherit;font-size:12.5px;background:#121217;color:var(--ink);border:1px solid var(--line);border-radius:7px;padding:5px}
.fp-btn{font:inherit;font-size:12.5px;border:1px solid var(--line);border-radius:7px;padding:5px 11px;background:var(--panel2);color:var(--ink);cursor:pointer}
.fp-btn:hover{border-color:var(--accent)} .fp-btn.go{border-color:#3fbf6f;color:#7be0a0} .fp-btn:disabled{opacity:.45;cursor:default}
.fp-cat{margin:16px 0 6px;font-size:14px;font-weight:650;color:#f0b040}
.fp-g{display:flex;flex-wrap:wrap;gap:8px}
.fp-f{width:176px;background:var(--panel);border:1px solid var(--line);border-top:4px solid var(--kc,#444);border-radius:8px;padding:4px;font-size:11.5px;position:relative}
.fp-f img{width:168px;height:168px;display:block;background:#2a2a2e;border-radius:5px;object-fit:cover}
.fp-f .n{height:30px;overflow:hidden;margin:3px 1px 0;color:var(--ink)} .fp-f .id{font-family:ui-monospace,Consolas,monospace;color:#9cf}
.fp-f label{position:absolute;top:8px;left:8px;background:rgba(0,0,0,.65);border-radius:6px;padding:2px 6px;color:#fff;cursor:pointer}
.fp-f .st{position:absolute;top:8px;right:8px;border-radius:999px;padding:1px 8px;font-size:11px;background:rgba(0,0,0,.7);color:var(--kc)}
.fp-note{font-size:12.5px;color:var(--dim);margin:0 0 8px;max-width:1100px}
`;
const KC = {none: '#444', waiting: '#f0b040', running: '#7ab8ff', done: '#3fbf6f', failed: '#e5534b', paused: '#999'};
const WORD = {waiting: 'try waiting', running: 'trying now', done: 'tried', failed: 'try failed', paused: 'try paused'};
let styled = false, words = '', cat = '', shown = 240, ticked = new Set();

async function load() {
  const v = document.getElementById('v-ffpalette');
  if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
  v.innerHTML = '<p style="color:var(--dim)">Reading the palette…</p>';
  let d;
  try {
    d = await api('/api/suite/ffpalette?id=' + encodeURIComponent(gid()) + '&words=' + encodeURIComponent(words) +
                  '&category=' + encodeURIComponent(cat) + '&limit=' + shown);
  } catch (e) { v.innerHTML = '<p>' + esc(e) + '</p>'; return; }
  if (d.error) { v.innerHTML = `<p>${esc(d.error)}</p><p class="fp-note">ff_palette.bat makes the palette (it finds the renders already made and makes only the rest).</p>`; return; }
  const t = d.tries || {};
  const cats = Object.entries(d.categories || {});
  let h = `<div class="fp-top"><b style="color:var(--ink)">Filter Forge palette</b>
    <span>${d.rendered} filters with a picture · tries: ${t.done || 0} done, ${t.waiting || 0} waiting, ${t.running || 0} now, ${t.failed || 0} failed</span>
    <input type="search" id="fp-q" placeholder="search: name, number, author, keyword (brick, rust, 871-2)" value="${esc(words)}">
    <select id="fp-c"><option value="">every category</option>${cats.map(([c, n]) =>
      `<option value="${esc(c)}"${c === cat ? ' selected' : ''}>${esc(c)} (${n})</option>`).join('')}</select>
    <button class="fp-btn go" id="fp-try" disabled>Try the ticked as full materials</button></div>
    <p class="fp-note">Tick a filter to try it as a full material: every channel (colour, normal, height, roughness, occlusion),
    1024 px, tiled when its preset is seamless. Tries wait at the back of the art queue and render the next time
    <b>ff_palette.bat</b> runs; each arrives in Art → Review &amp; approve with the version of Filter Forge that rendered it and
    its licence line. Judge a filter by its picture, not its name. Filter Forge renders on Windows only; this page works anywhere.</p>`;
  let last = null;
  for (const f of d.filters) {
    if (f.category !== last) { if (last !== null) h += '</div>'; h += `<div class="fp-cat">${esc(f.category)}</div><div class="fp-g">`; last = f.category; }
    const st = f.try || 'none', can = st === 'none' || st === 'failed';
    h += `<div class="fp-f" style="--kc:${KC[st] || '#444'}" title="${esc((f.author ? 'by ' + f.author + ' · ' : '') + 'picture rendered by ' + (f.rendered_by || '?') + (f.try_licence ? '\ntry: ' + f.try_licence : ''))}">
      <img loading="lazy" src="/suite/ffthumb?id=${encodeURIComponent(gid())}&f=${encodeURIComponent(f.id)}" alt="">
      ${can ? `<label><input type="checkbox" data-f="${esc(f.id)}"${ticked.has(f.id) ? ' checked' : ''}> try</label>` : ''}
      ${st !== 'none' ? `<span class="st">${esc(WORD[st] || st)}</span>` : ''}
      <div class="n">${esc(f.name || '')}${f.editors_pick ? ' ★' : ''}</div><span class="id">#${esc(f.id)}</span>${f.seamless ? ' · tiles' : ''}</div>`;
  }
  if (last !== null) h += '</div>';
  if (!d.filters.length) h += '<p style="color:var(--dim)">Nothing matches.</p>';
  if (d.filters_total > d.filters.length) h += `<p><button class="fp-btn" id="fp-more">Show more (${d.filters.length} of ${d.filters_total})</button></p>`;
  v.innerHTML = h;
  const btn = v.querySelector('#fp-try');
  const count = () => { btn.disabled = !ticked.size; btn.textContent = ticked.size ? `Try the ticked as full materials (${ticked.size})` : 'Try the ticked as full materials'; };
  count();
  v.querySelectorAll('input[data-f]').forEach(c => c.onchange = () => { c.checked ? ticked.add(c.dataset.f) : ticked.delete(c.dataset.f); count(); });
  let timer = null;
  v.querySelector('#fp-q').oninput = e => { clearTimeout(timer); timer = setTimeout(() => { words = e.target.value; shown = 240; load(); }, 350); };
  v.querySelector('#fp-c').onchange = e => { cat = e.target.value; shown = 240; load(); };
  const more = v.querySelector('#fp-more'); if (more) more.onclick = () => { shown += 480; load(); };
  btn.onclick = async () => {
    btn.disabled = true;
    const r = await post('ffpalette_try', {game: gid(), ids: [...ticked]});
    toast(r.message, r.ok);
    if (r.ok) ticked.clear();
    load();
  };
}
window.loadFFPalette = load;
})();
